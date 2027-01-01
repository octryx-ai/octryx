from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path
from typing import Any

from .answer_quality_bounds import _absence_marks
from .answer_quality_quantities import quantity_marks
from .answer_quality_scope import _MAX_TEXT, scope
from .answer_quality_status import _states_nonimplementation, _states_nonresolution
from .answer_quality_text import _KEY, _WORD, _cited, _digest, _keys, _revisions
from .state import write_private_json

_AUTHOR = re.compile(rf"^###\s+({_WORD} {_WORD}(?: {_WORD})?),\s*\d{{4}}-\d{{2}}-\d{{2}}", re.M)
_SERVERS = ("mcp__octryx-knowledge__", "mcp__octryx_knowledge__")
_TOOLS = {f"{server}knowledge_{op}" for server in _SERVERS for op in ("search", "read")}
# Graph results locate evidence. They never count as evidence and stay unavailable during a revision.
_GRAPH_TOOLS = {f"{server}code_graph_{op}" for server in _SERVERS for op in ("search", "summary", "impact")}
_REASON = re.compile(
    r"\b(?:for this reason|therefore|because|rationale|as a result|deshalb|daher|aus diesem grund|weil|begründung)\b",
    re.I,
)
_MAX_LISTED = 24  # Keys named in one correction


def _turn(hook: dict[str, Any]) -> str:
    turn = hook.get("prompt_id") or hook.get("turn_id")
    return _digest(str(turn))[:24] if turn else ""


def _result(value: Any) -> dict:
    if isinstance(value, dict):
        if value.get("isError"):
            return {}
        if isinstance(value.get("structuredContent"), dict):
            value = value["structuredContent"]
        elif "content" in value and "state" not in value:
            value = value["content"]
    if isinstance(value, list) and value and isinstance(value[0], dict):
        value = value[0].get("text")
    if isinstance(value, str):
        value = json.loads(value)
    return value if isinstance(value, dict) and value.get("state") == "ok" else {}


def _report(row):
    key = row.get("evidence_key")
    day = row.get("recorded_on") or row.get("valid_from")
    if _keys([key]) and isinstance(day, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", day):
        return key.lower(), date.fromisoformat(day).isoformat()
    return None


def _read_keys(records) -> set[str]:
    # Only passages inside a window that knowledge_read returned. Listed context does not count.
    return {key for row in records for key in row.get("passages", [])}


def _unread_reasons(records, cited, flags):
    candidates = _keys(key for row in records for key in row.get("reasons", [])) - _read_keys(records)
    revisions = _revisions(cited)
    if not cited and (flags.get("why") or flags.get("read")):
        # Omitting every reference must not hide an explanation that was found but never opened.
        revisions = _revisions(candidates)
    return sorted((k for k in candidates if k.split(":")[0] in revisions),
                  key=lambda k: (k.split(":")[0], int(k.split(":")[1])))


def _graph_leads(records) -> set[str]:
    return {k for r in records for k in r.get("leads", [])} - {k for r in records for k in r["keys"]}


def _to_open(records, cited, flags) -> list[str]:
    wanted = cited & _graph_leads(records)
    if flags.get("read"):
        revisions = _revisions(cited)
        wanted |= cited & {k for r in records for k in r["keys"]}
        wanted |= {k for r in records for k in r["reports"] if k.split(":")[0] in revisions}
        wanted |= {later for r in records for k, later in r["links"] if k in cited}
    return sorted(wanted - _read_keys(records))[:_MAX_LISTED]


def _cited_reports(records, cited) -> list[tuple[str, str]]:
    revisions = _revisions(cited)
    return [(day, key) for r in records for key, day in r["reports"].items() if key.split(":")[0] in revisions]


def _stating(data: dict, passages: list[str], rows: list[dict]) -> set[str]:
    # Kept per key, so that a statement about another document cannot support a cited one.
    text = data.get("text", "")
    stated = set(passages) if passages and _states_nonimplementation(text[:_MAX_TEXT]) else set()
    return stated | _keys(row.get("evidence_key") for row in rows if any(
        isinstance(value, str) and _states_nonimplementation(value[:_MAX_TEXT]) for value in row.values()))


_LABEL = re.compile(rf"^\[({_KEY.pattern})\]\r?$", re.M)


def _excerpts(data: dict, opened: set[str]) -> dict[str, str]:
    # A multi-passage read labels each excerpt. Neighbours are not interchangeable citations.
    if not opened:
        return {}
    text = data.get("text", "")[:_MAX_TEXT]
    if len(opened) == 1:
        return dict.fromkeys(opened, text)
    labels = list(_LABEL.finditer(text))
    if len(labels) != len(opened) or {m[1] for m in labels} != opened:
        return {}
    ends = [m.start() for m in labels[1:]] + [len(text)]
    return {m[1]: text[m.end():end] for m, end in zip(labels, ends, strict=True)}


def _unfixed_passages(data: dict, opened: set[str]) -> set[str]:
    return {key for key, text in _excerpts(data, opened).items() if _states_nonresolution(text)}


def facts(data: dict, *, reading: bool, salt: str) -> dict:
    context = data.get("decision_context") or {}
    keys = _keys([data.get("evidence_key"), *data.get("passage_keys", [])])
    opened = set(keys) if reading else set()
    passages = sorted(opened)
    reasons = sorted(_keys(row.get("evidence_key") for row in data.get("evidence", [])
                           for value in (row.get("text"), row.get("excerpt"))
                           if isinstance(value, str) and _REASON.search(value[:10000])))
    rows = [*data.get("evidence", []), *context.get("signals", []), *(data.get("facts") or {}).get("facts", [])]
    keys.update(_keys(row.get("evidence_key") for row in rows))
    snippets = [value for row in rows for value in row.values() if isinstance(value, str)]
    nonimplementation = _stating(data, passages, rows)
    reports, links = {}, []
    for group in (context.get("chronology") or {}).get("histories", []):
        for row in group.get("events", []):
            if record := _report(row):
                key, day = record
                keys.add(key)
                if (reading and data.get("current") is True and key == group.get("latest_report_key")
                        and "implementation_report" in row.get("signals", [])):
                    reports[key] = max(day, reports.get(key, ""))
        for row in group.get("related_later_evidence", []):
            if record := _report(row):
                keys.add(record[0])
                for origin in _keys(group.get("compare_in_order", [])[:1]):
                    links.append([origin, record[0]])
    # Decision context supports a read only where it belongs to the same document revision.
    later = {key for _, key in links}
    opened |= {key for key in keys - later if key.split(":")[0] in _revisions(opened)}
    # Unlike nonimplementation, a search hit that was never opened does not show that an issue persists.
    nonresolution = _unfixed_passages(data, opened)
    # Kept with the record because the check compares subjects without knowing the turn.
    absence_salt = _digest(salt + "absence")[:24]
    excerpts = _excerpts(data, set(passages))
    absences = _absence_marks(excerpts, absence_salt)
    authors = [_digest(salt + name.casefold()) for name in _AUTHOR.findall(data.get("text", ""))[:32]]
    return {"keys": sorted(keys), "reports": reports, "links": links, "authors": authors, "read": reading,
            "opened": sorted(opened), "passages": passages, "reasons": reasons,
            "nonimplementation": sorted(nonimplementation), "nonresolution": sorted(nonresolution),
            "quantities": quantity_marks(excerpts, salt),
            "absences": absences, "absence_salt": absence_salt,
            "scope": scope(data.get("text", "") if reading else "", salt),
            "support": scope("\n".join(snippets), salt)}


def _called_tool(hook: dict) -> tuple[str, bool]:
    name, arguments = str(hook.get("tool_name") or ""), hook.get("tool_input")
    server = name.removesuffix("tool_call")
    if server in _SERVERS and isinstance(arguments, dict):
        return f"{server}{arguments.get('name')}", True
    return name, False


def observe(folder: Path, hook: dict) -> None:
    tool, wrapped = _called_tool(hook)
    turn = _turn(hook)
    if (not turn or tool not in _TOOLS | _GRAPH_TOOLS or hook.get("hook_event_name") != "PostToolUse"
            or hook.get("agent_id")):
        return
    if tool in _GRAPH_TOOLS:
        # Any key in a graph result is only a lead, so its position in the result does not matter.
        raw = json.dumps(hook.get("tool_response"), default=str)[:_MAX_TEXT].replace("\\n", " ")
        leads = sorted(_cited(raw))[:1024]
        if not leads:
            return
        record = {**facts({}, reading=False, salt=turn), "leads": leads}
    else:
        data = _result(hook.get("tool_response"))
        if wrapped and not data:
            return
        record = facts(data, reading=bool(data) and tool.endswith("_read"), salt=turn)
    if len(record["keys"]) <= 1024:
        call = _digest(str(hook.get("tool_use_id") or record))[:24]
        write_private_json(folder / f"quality-{turn}-{call}.json", record, secret=not (folder / "quality-job").exists())
