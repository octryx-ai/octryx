"""The agent checks on one pull request, asked of the review model in bounded calls (a few checks, one diff part
each: nothing is dropped); each gets its own status, failure only for a blocking check that fails."""

from __future__ import annotations

import json
import logging
import re
from typing import Any

from ....models.runtime import AgentCheck, TeamAgentCheck
from .scope import matched_paths, repository_matches

logger = logging.getLogger(__name__)

CHECKS_PER_CALL = 8
DIFF_PART_CHARS = 60_000
STATUS_PREFIX = "octryx/check/"
VERDICTS = ("pass", "fail", "not_applicable")
ANSWER_CONTRACT = ('Answer only with JSON: {"results": [{"key": "...", "verdict": "pass" | "fail" | '
                   '"not_applicable", "evidence": ["path:line"], "why": "..."}]}.')
UNREADABLE = "the pull request's diff could not be read"
SEVERITY = {"fail": 2, "pass": 1, "not_applicable": 0}
_BLOCK = re.compile(r"^diff --git ", re.M)
_NEW, _OLD = re.compile(r"^\+\+\+ (.+)$", re.M), re.compile(r"^--- (.+)$", re.M)


def _path(raw: str) -> str:
    text = raw.split("\t", 1)[0].strip()
    if text.startswith('"') and text.endswith('"'):  # git quotes names with special characters, C-style
        text = text[1:-1].encode("latin-1", "backslashreplace").decode("unicode_escape").encode("latin-1").decode(
            "utf-8", "replace")
    return text[2:] if text.startswith(("a/", "b/")) else ""


def file_diffs(diff: str) -> dict[str, str]:
    # Named by the +++ (or, for a deleted file, ---) line: the diff --git header splits wrongly on names with spaces.
    starts = [match.start() for match in _BLOCK.finditer(diff or "")]
    files: dict[str, str] = {}
    for index, start in enumerate(starts):
        block = diff[start: starts[index + 1] if index + 1 < len(starts) else len(diff)]
        new, old = _NEW.search(block), _OLD.search(block)
        name = (_path(new.group(1)) if new else "") or (_path(old.group(1)) if old else "")
        if not name:
            header = block.split("\n", 1)[0].rsplit(" b/", 1)
            name = header[1].strip() if len(header) == 2 else ""
        if name:
            files[name] = files.get(name, "") + block
    return files


def parts(files: dict[str, str], paths: list[str]) -> list[str]:
    # A file larger than one part is cut into consecutive slices, so the whole change is always read.
    pieces = [text[start: start + DIFF_PART_CHARS] for path in paths for text in [files.get(path, "")]
              for start in range(0, max(len(text), 1), DIFF_PART_CHARS) if text]
    grouped: list[str] = []
    for piece in pieces:
        if grouped and len(grouped[-1]) + len(piece) <= DIFF_PART_CHARS:
            grouped[-1] += piece
        else:
            grouped.append(piece)
    return grouped


def answers(found: dict[str, Any] | None, keys: list[str]) -> dict[str, dict[str, Any]]:
    if not isinstance(found, dict):
        return {}
    out: dict[str, dict[str, Any]] = {}
    for item in found.get("results") or [] if isinstance(found.get("results"), list) else []:
        key = str(item.get("key") or "") if isinstance(item, dict) else ""
        if key not in keys or item.get("verdict") not in VERDICTS:
            continue
        given = item.get("evidence") if isinstance(item.get("evidence"), list) else []
        evidence = [str(place)[:200] for place in given if isinstance(place, str)][:20]
        why = " ".join(str(item.get("why") or "").split())[:300]
        said = {"verdict": item["verdict"], "evidence": evidence, "why": why}
        if key not in out or SEVERITY[said["verdict"]] > SEVERITY[out[key]["verdict"]]:  # a repeated key: the worst
            out[key] = said
    return out


def scoped(said: dict[str, Any] | None, paths: list[str]) -> dict[str, Any] | None:
    # A batch shows every check the files of all its checks: a failure placed only outside this check's files is not
    # this check's.
    if said is None or said["verdict"] != "fail" or not said["evidence"]:
        return said
    inside = [place for place in said["evidence"] if place.split(":", 1)[0] in paths]
    return {**said, "evidence": inside} if inside else {**said, "verdict": "not_applicable", "evidence": []}


def combined(found: list[dict[str, Any] | None]) -> dict[str, Any]:
    if any(item is not None and item["verdict"] == "fail" for item in found):
        failed = [item for item in found if item is not None and item["verdict"] == "fail"]
        places = list(dict.fromkeys(place for item in failed for place in item["evidence"]))
        return {"verdict": "fail", "evidence": places[:20],
                "why": failed[0]["why"]}
    if any(item is None for item in found):
        return {"verdict": "error", "evidence": [], "why": "the review model gave no answer for this check"}
    verdict = "pass" if any(item["verdict"] == "pass" for item in found) else "not_applicable"
    return {"verdict": verdict, "evidence": [], "why": next((item["why"] for item in found if item["why"]), "")}


def ref(check: Any) -> str:
    # Keys are unique per Workspace and per team: the team's own short id keeps two teams' checks and the
    # Workspace's apart in the model's answers and in the status contexts.
    return f"team/{str(check.team_id)[:8]}/{check.key}" if isinstance(check, TeamAgentCheck) else str(check.key)


def status(check: AgentCheck, result: dict[str, Any]) -> dict[str, Any]:
    verdict, why = result["verdict"], result["why"]
    if verdict == "fail":
        state = "failure" if check.severity == "blocking" else "success"
        words = f"{'Fails' if check.severity == 'blocking' else 'Warning'}: {why or check.name}"
    elif verdict == "error":
        state, words = "error", f"Not checked: {why}"
    else:
        state, words = "success", "Passes" if verdict == "pass" else "Not applicable to this change"
    return {"state": state, "description": words[:140], "context": f"{STATUS_PREFIX}{ref(check)}"}


async def _ask(model: Any, batch: list[AgentCheck], diff: str, part: str) -> dict[str, dict[str, Any]]:
    from ...prompt_catalog import render_prompt

    rules = "\n".join(json.dumps({"key": ref(check), "name": check.name, "rule": check.rule,
                                  "files": list(dict(check.scope or {}).get("paths") or []) or "every changed file"})
                       for check in batch)
    system = render_prompt("coding.agent_checks.system", answer_contract=ANSWER_CONTRACT)
    user = render_prompt("coding.agent_checks.task", checks=rules, part=part, diff=diff)
    try:
        answered = await model.answer(system=system, user=user)
    except Exception:  # noqa: BLE001 - every check of the call is reported as not checked, never as passed
        logger.warning("agent_checks.call_failed", exc_info=True)
        return {}
    return answers(getattr(answered, "answer", None), [ref(check) for check in batch])


async def run_checks(checks: list[AgentCheck], *, repository: str, diff: str | None,
                     model: Any) -> list[dict[str, Any]]:
    if diff is None:  # unreadable is not empty: nothing was checked, so nothing passes
        return [{"check": check, "verdict": "error", "evidence": [], "why": UNREADABLE} for check in checks]
    files = file_diffs(diff)
    results: list[dict[str, Any]] = []
    asked: list[tuple[AgentCheck, list[str]]] = []
    for check in checks:
        paths = matched_paths(dict(check.scope or {}), list(files)) if repository_matches(
            dict(check.scope or {}), repository) else []
        if paths:
            asked.append((check, paths))
        else:
            results.append({"check": check, "verdict": "not_applicable", "evidence": [],
                            "why": "no file of its scope changed"})
    for start in range(0, len(asked), CHECKS_PER_CALL):
        batch = asked[start: start + CHECKS_PER_CALL]
        pieces = parts(files, sorted({path for _check, paths in batch for path in paths}))
        found: dict[str, list[dict[str, Any] | None]] = {ref(check): [] for check, _paths in batch}
        for index, piece in enumerate(pieces):
            said = await _ask(model, [check for check, _paths in batch], piece,
                              f"part {index + 1} of {len(pieces)}") if not isinstance(model, str) else {}
            for check, paths in batch:
                found[ref(check)].append(scoped(said.get(ref(check)), paths))
        for check, _paths in batch:
            result = combined(found[ref(check)])
            if isinstance(model, str):
                result = {"verdict": "error", "evidence": [], "why": model}
            results.append({"check": check, **result})
    return results


__all__ = ["CHECKS_PER_CALL", "DIFF_PART_CHARS", "STATUS_PREFIX", "UNREADABLE", "answers", "combined", "file_diffs",
           "parts", "ref", "run_checks", "scoped", "status"]
