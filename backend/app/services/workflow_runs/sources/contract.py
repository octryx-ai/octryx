"""The source contract a flow's Gather reads through: one read-only operation, normalized items; an answer outside
the schema is refused. Built-in adapters register here; a plugin source answers through its MCP tool."""

from __future__ import annotations

import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

MAX_ITEMS = 200
MAX_RAW_BYTES = 8 * 1024
ITEM_TEXT_FIELDS = ("id", "title", "kind", "status", "assignee", "customer", "parent", "link")
ITEM_TIME_FIELDS = ("created_at", "updated_at")
QUERY_FIELDS = frozenset({"kinds", "since", "until", "status", "assignee", "text", "limit", "cursor"})


class SourceContractError(ValueError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True, slots=True)
class SourceRequest:
    workspace_id: str | None
    query: dict[str, Any]
    run: Any = None  # the flow run the read belongs to: a connector call runs as its requester and is audited with it
    settings: dict[str, Any] = field(default_factory=dict)  # the Workspace's binding of this source
    requester: Any = None  # outside a run (a flow's change watch): the person the read is made as


Adapter = Callable[[Any, SourceRequest], Awaitable[dict[str, Any]]]
SettingsCheck = Callable[[dict[str, Any]], dict[str, Any]]
# Whether the Workspace's connector config lets the source read what its settings name; raises SourceContractError.
AdmitsCheck = Callable[[dict[str, Any], dict[str, Any]], None]


def _no_settings(_raw: dict[str, Any]) -> dict[str, Any]:
    return {}


def _admits_all(_config: dict[str, Any], _settings: dict[str, Any]) -> None:
    return None


@dataclass(frozen=True, slots=True)
class Source:
    key: str
    adapter: Adapter
    external: bool
    title: str
    settings: SettingsCheck
    admits: AdmitsCheck
    lists: str = ""  # what its items are, in a person's words (the flow generator shows it to the model)
    # The query fields it takes; None: all of QUERY_FIELDS. Checked when a flow is saved and when it runs.
    query_fields: frozenset[str] | None = None


_SOURCES: dict[str, Source] = {}
# Sources whose keys are not known up front (one per installed plugin source): a prefix and the Source for a key.
_FAMILIES: dict[str, Callable[[str], Source | None]] = {}


def register_source(key: str, adapter: Adapter, *, external: bool = False, title: str = "",
                    settings: SettingsCheck = _no_settings, admits: AdmitsCheck = _admits_all, lists: str = "",
                    query_fields: frozenset[str] | None = None) -> None:
    # external: its items carry text written outside the company (customers).
    _SOURCES[key] = Source(key, adapter, external, title or key, settings, admits, lists, query_fields)


def unregister_source(key: str) -> None:
    _SOURCES.pop(key, None)


def plain_source(key: str, adapter: Adapter, *, external: bool, title: str) -> Source:
    return Source(key, adapter, external, title, _no_settings, _admits_all)


def register_source_family(prefix: str, source_of: Callable[[str], Source | None]) -> None:
    _FAMILIES[prefix] = source_of


def _family_source(key: str) -> Source | None:
    for prefix, source_of in _FAMILIES.items():
        if key.startswith(prefix):
            return source_of(key)
    return None


def is_known_source(key: str) -> bool:
    return key in _SOURCES or _family_source(key) is not None


def source_is_external(key: str) -> bool:
    # A source nobody vouched for counts as external.
    source = _SOURCES.get(key) or _family_source(key)
    return source is None or source.external


def source_keys() -> list[str]:
    return sorted(_SOURCES)


def registered_source(key: str) -> Source:
    source = _SOURCES.get(key) or _family_source(key)
    if source is None:
        raise SourceContractError("unknown_source", f"No source named '{key}' is available.")
    return source


def source_adapter(key: str) -> Adapter:
    return registered_source(key).adapter


def source_settings(key: str, raw: Any) -> dict[str, Any]:
    if raw is not None and not isinstance(raw, dict):
        raise SourceContractError("source_settings_invalid", "A source's settings are an object.")
    return registered_source(key).settings(dict(raw or {}))


def source_admits(key: str, config: dict[str, Any], settings: dict[str, Any]) -> None:
    registered_source(key).admits(config, settings)


_RELATIVE = re.compile(r"^-(\d{1,5})([mhd])$")
_MINUTES = {"m": 1, "h": 60, "d": 1440}


def minutes_ago(value: Any) -> int | None:
    # since/until as a window back from the run ("-24h"), so a scheduled flow reads the same span every morning.
    if value in (None, ""):
        return None
    if match := _RELATIVE.match(str(value).strip()):
        return int(match.group(1)) * _MINUTES[match.group(2)]
    try:
        moment = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        raise SourceContractError("source_query_invalid",
                                  "since and until are like '-24h' or an ISO date-time.") from None
    moment = moment if moment.tzinfo else moment.replace(tzinfo=UTC)
    return max(0, int((datetime.now(UTC) - moment).total_seconds() // 60))


def normalized_query(raw: Any) -> dict[str, Any]:
    query = dict(raw or {}) if isinstance(raw, dict) else None
    if query is None:
        raise SourceContractError("source_query_invalid", "The query is an object.")
    if unknown := sorted(set(query) - QUERY_FIELDS):
        raise SourceContractError("source_query_invalid", f"Unknown query fields: {', '.join(unknown)}.")
    try:
        limit = int(query.get("limit") or MAX_ITEMS)
    except (TypeError, ValueError):
        raise SourceContractError("source_query_invalid", "limit is a number.") from None
    for bound in ("since", "until"):
        minutes_ago(query.get(bound))
    return {**query, "limit": max(1, min(limit, MAX_ITEMS))}


def source_query(key: str, raw: Any) -> dict[str, Any]:
    query = normalized_query(raw)
    source = registered_source(key)
    taken = source.query_fields
    asked = sorted(name for name, value in query.items() if name != "limit" and value not in (None, "", [])
                   and taken is not None and name not in taken)
    if asked:
        takes = ", ".join(sorted(taken - {"limit"})) or "no time window or filter"
        raise SourceContractError("source_query_invalid", f"'{source.title}' takes {takes}, not {', '.join(asked)}: "
                                  "remove it from the Read block and save the flow again.")
    return query


def _time(value: Any, field: str) -> str | None:
    if value in (None, ""):
        return None
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).isoformat()
    except ValueError:
        raise SourceContractError("source_item_invalid", f"{field} is an ISO date-time.") from None


def normalized_item(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict) or not str(raw.get("id") or "").strip() or not str(raw.get("title") or "").strip():
        raise SourceContractError("source_item_invalid", "Every item has an id and a title.")
    item: dict[str, Any] = {field: (str(raw[field])[:500] if raw.get(field) not in (None, "") else None)
                            for field in ITEM_TEXT_FIELDS}
    item.update({field: _time(raw.get(field), field) for field in ITEM_TIME_FIELDS})
    item["external"] = raw.get("external") is True  # this item's text was written outside the company
    record = raw.get("raw")
    if record is not None:
        import json

        encoded = json.dumps(record, default=str)
        item["raw"] = record if len(encoded.encode()) <= MAX_RAW_BYTES else {"truncated": encoded[:MAX_RAW_BYTES]}
    return item


def normalized_answer(answer: Any, limit: int) -> dict[str, Any]:
    items = answer.get("items") if isinstance(answer, dict) else None
    if not isinstance(items, list):
        raise SourceContractError("source_answer_invalid", "A source answers with a list of items.")
    cursor = answer.get("next_cursor")
    return {"items": [normalized_item(item) for item in items[:limit]],
            "next_cursor": str(cursor)[:500] if cursor not in (None, "") else None}


async def list_items(db: Any, key: str, request: SourceRequest) -> dict[str, Any]:
    adapter = source_adapter(key)
    query = source_query(key, request.query)
    answer = await adapter(db, SourceRequest(request.workspace_id, query, request.run, request.settings,
                                             request.requester))
    return normalized_answer(answer, query["limit"])


__all__ = ["MAX_ITEMS", "Source", "SourceContractError", "SourceRequest", "is_known_source", "list_items",
           "minutes_ago", "normalized_answer", "normalized_item", "normalized_query", "plain_source", "register_source",
           "register_source_family", "registered_source", "source_adapter", "source_admits", "source_is_external",
           "source_keys", "source_query", "source_settings", "unregister_source"]
