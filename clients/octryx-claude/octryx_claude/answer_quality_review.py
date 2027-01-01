from __future__ import annotations

from pathlib import Path

from .answer_quality_causes import _asserts_relative_cause, _claims_verified_cause, _states_cause
from .answer_quality_claims import _unattributed_status, _uncited_location
from .answer_quality_evidence import _MAX_LISTED, _cited_reports, _to_open, _turn, _unread_reasons
from .answer_quality_findings import findings
from .answer_quality_rules import (
    _ATTRIBUTION,
    _INTERPRET,
    _READING,
    _RULES,
    _SCOPE,
    _STYLE,
    _WRITING,
    _brevity,
    _final_length,
)
from .answer_quality_status import _claims_nonimplementation, _claims_nonresolution, _plain
from .answer_quality_text import _cited, _digest, _sentences, _word_count, prose
from .state import read_json, write_private_json


def _draft_hints(answer: str, issues: list[str], flags: dict) -> list[str]:
    # Give positions and counts only. Never copy untrusted prose into hook instructions.
    hints = []
    text = prose(answer)
    for issue, checks, repair in (
        ("nonimplementation_claim", (_claims_nonimplementation, _claims_nonresolution),
         "Describe the workaround separately. Leave the fix open unless explicitly documented."),
        ("cause_attribution", (_asserts_relative_cause, _claims_verified_cause, _states_cause),
         "Name the source for the proposed cause. Describe observed symptoms separately."),
    ):
        if issue not in issues:
            continue
        for line, raw in enumerate(text.splitlines(), 1):
            if any(check(part) for part in _sentences(_plain(raw)) for check in checks):
                hints.append(f"Review line {line} of your draft. {repair}")
                break
    if "unattributed_status" in issues:
        for line, raw in enumerate(text.splitlines(), 1):
            position = next((i for i, part in enumerate(_sentences(raw), 1) if _unattributed_status(part)), None)
            if position:
                hints.append(f"Check the implementation status on line {line}, sentence {position} of your draft.")
                break
    if "uncited_claim" in issues:
        if location := _uncited_location(answer, keys_required=bool(flags.get("keys"))):
            hints.append(f"Check the claim in block {location[0]}, sentence {location[1]} of your draft.")
            if location[0] == 1:
                hints.append("Cite the opening claim directly or remove it if the cited details already cover it.")
    if limit := flags.get("limit"):
        count = _word_count(text)
        excess = f" It is over the limit by {count - limit}." if count > limit else ""
        hints.append(f"Your draft has {count} words of prose.{excess} "
                     f"Rewrite within {limit} words instead of appending.")
    if flags.get("keys") or flags.get("read"):
        hints.append("Keep a supporting key next to each new or revised figure, cause and conclusion.")
    return hints


def _reminders(answer: str, issues: list[str], records: list[dict], cited: set[str], flags: dict) -> list[str]:
    reminders = _draft_hints(answer, issues, flags)
    reminders.extend(_RULES[i] for i in issues if i in _RULES)
    candidates = _unread_reasons(records, cited, flags)[:_MAX_LISTED]
    if candidates:
        reminders.append("Read these candidate explanations in the same revision before revising. Use "
                         "knowledge_read: " + ", ".join(candidates))
    if pending := [key for key in _to_open(records, cited, flags) if key not in candidates]:
        reminders.append("Open these passages with knowledge_read before relying on them: " + ", ".join(pending))
    if flags.get("read") or "graph_lead" in issues:
        reminders.append(_READING)
    if flags.get("limit"):
        reminders.append(_brevity(flags["limit"]))
    if any(r["reports"] for r in records) and "chronology" not in issues:
        reminders.append(_RULES["chronology"])
    if flags.get("why") or flags.get("consequence"):
        reminders.append(_INTERPRET)
    if "chronology" in issues:
        if reports := _cited_reports(records, cited):
            day, key = max(reports)
            reminders.append(f"Check the applicable report dated {day} ({key}) before revising.")
    reminders.extend((_ATTRIBUTION, _SCOPE))
    if flags.get("private") and "author" not in issues:
        reminders.append(_RULES["author"])
    if flags.get("keys") and "missing_key" not in issues:
        reminders.append(_RULES["missing_key"])
    reminders.append("Return only the corrected answer in the requested language and format. "
                     "No process notes. Keep attribution and the full key in the same sentence as each status. "
                     "Do not repeat actions.")
    if flags.get("limit"):
        # Last, because the reminders above ask for additions that the limit has to absorb.
        reminders.append(_final_length(flags["limit"]))
    return reminders


def _extra_retries(folder: Path, answer: str, issues: list[str], prior: dict) -> tuple[bool, bool]:
    managed = (folder / "quality-job").exists()
    evidence_retry = bool(managed and prior.get("retried") and not prior.get("evidence_retry")
                          and set(issues) - _STYLE and prior.get("first_issues")
                          and set(prior["first_issues"]) <= _STYLE)
    # A successful content repair, advisory or not, may have introduced one new writing issue.
    # Never retry the same problem.
    first = set(prior.get("first_issues") or ())
    writing_retry = bool(prior.get("state") == "revise" and not prior.get("writing_retry")
                         and not prior.get("evidence_retry")
                         and first - _WRITING and not first & set(issues)
                         and set(issues) <= _WRITING
                         and (managed or set(issues) != {"too_long"})
                         and prior.get("answer_digest") != _digest(answer))
    return evidence_retry, writing_retry


def _claim_retry(folder: Path, turn: str, evidence_retry: bool, writing_retry: bool) -> bool:
    prefix = "quality-evidence-retry" if evidence_retry else "quality-retry"
    if writing_retry:
        prefix = "quality-writing-retry"
    try:
        (folder / f"{prefix}-{turn}").touch(mode=0o600, exist_ok=False)
    except FileExistsError:
        return False
    return True


def review(folder: Path, hook: dict) -> dict | None:
    turn, answer = _turn(hook), hook.get("last_assistant_message")
    if (not turn or hook.get("hook_event_name") != "Stop" or hook.get("agent_id")
            or not isinstance(answer, str) or not answer.strip()):
        return None
    paths = list(folder.glob(f"quality-{turn}-*.json"))
    status = folder / f"quality-verdict-{turn}.json"
    flags = read_json(folder / f"quality-request-{turn}.json")
    if not flags and hook.get("turn_id") and not hook.get("prompt_id"):
        flags = read_json(folder / "quality-request-.json")
    cited = _cited(answer)
    if not paths and not (cited and flags.get("keys")):
        return None
    records = [read_json(path) for path in paths]
    applicable = cited or any(flags.values()) or any(r["read"] for r in records)
    issues = findings(answer, records, flags, turn) if applicable else []
    prior = read_json(status)
    evidence_retry, writing_retry = _extra_retries(folder, answer, issues, prior)
    retry = bool(issues and (not prior.get("retried") or evidence_retry or writing_retry)
                 and not hook.get("stop_hook_active"))
    if retry:
        retry = _claim_retry(folder, turn, evidence_retry, writing_retry)
    state = "checked" if applicable and any(r["keys"] for r in records) else "not_applicable"
    if issues and not retry and set(issues) <= _STYLE:
        state = "warning"
    elif issues:
        state = "revise" if retry else "unresolved"
    write_private_json(status, {
        "issues": issues, "state": state,
        "first_issues": prior.get("first_issues", issues), "retried": retry or bool(prior.get("retried")),
        "evidence_retry": bool(prior.get("evidence_retry") or (retry and evidence_retry)),
        "writing_retry": bool(prior.get("writing_retry") or (retry and writing_retry)),
        "answer_digest": _digest(answer),
    }, secret=True)
    if retry:
        return {"decision": "block", "reason": " ".join(_reminders(answer, issues, records, cited, flags))}
    return None


def advisory_only(verdict: dict) -> bool:
    return set(verdict.get("issues") or ()) <= _STYLE


def reinstate(folder: Path, turn: str, answer: str) -> bool:
    # Accept an earlier answer as a warning, if it still has only advisory issues.
    # The revision may have opened evidence that the earlier check did not know about.
    records = [read_json(path) for path in folder.glob(f"quality-{turn}-*.json")]
    issues = findings(answer, records, read_json(folder / f"quality-request-{turn}.json"), turn)
    if not advisory_only({"issues": issues}):
        return False
    status = folder / f"quality-verdict-{turn}.json"
    write_private_json(status, {**read_json(status), "issues": issues, "state": "warning",
                                "answer_digest": _digest(answer)}, secret=True)
    return True
