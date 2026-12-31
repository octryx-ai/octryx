"""ServiceNow source: the Workspace's connector lists the bound table with plain conditions only (a value never starts
a new condition) and relative windows; the connector ANDs its own assignment-group limit with them."""

from __future__ import annotations

import re
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from .connector_read import MAX_VALUE, connector_answer, query_kinds
from .contract import SourceContractError, SourceRequest, minutes_ago

LIST_TOOL = "list_servicenow_records"
_TABLE = re.compile(r"^[a-z][a-z0-9_]{1,79}$")
FIELDS = ("sys_id", "number", "short_description", "state", "priority", "assigned_to", "assignment_group",
          "caller_id", "opened_at", "sys_created_on", "sys_updated_on", "parent")
PAGE = 100


def servicenow_settings(raw: dict[str, Any]) -> dict[str, Any]:
    table = str(raw.get("table") or "incident").strip()
    if not _TABLE.match(table):
        raise SourceContractError("source_settings_invalid", "Name the ServiceNow table, like 'incident'.")
    return {"table": table}


def _value(value: Any) -> str:
    text = str(value).strip()
    if (not text or len(text) > MAX_VALUE or "^" in text or any(ord(char) < 32 for char in text)
            or text.lower().startswith("javascript:")):  # ServiceNow evaluates such a value as a script
        raise SourceContractError("source_query_invalid", "A query value is one line of plain text without '^'.")
    return text


def encoded_query(query: dict[str, Any]) -> str:
    parts = []
    for bound, operator in (("since", "RELATIVEGT"), ("until", "RELATIVELT")):
        if (minutes := minutes_ago(query.get(bound))) is not None:
            parts.append(f"sys_updated_on{operator}@minute@ago@{minutes}")
    for field, column in (("status", "state"), ("assignee", "assigned_to.name")):
        if query.get(field) not in (None, ""):
            parts.append(f"{column}={_value(query[field])}")
    if query.get("text") not in (None, ""):
        parts.append(f"short_descriptionLIKE{_value(query['text'])}")
    return "^".join([*parts, "ORDERBYDESCsys_updated_on"])


def _shown(value: Any) -> Any:
    return value.get("display_value") if isinstance(value, dict) else value


def _utc(value: Any) -> str | None:
    # The stored value, never the display one: that follows the integration user's date format and time zone.
    stored = str((value.get("value") if isinstance(value, dict) else value) or "").strip()
    return f"{stored.replace(' ', 'T')}+00:00" if stored else None


def _item(record: dict[str, Any], table: str) -> dict[str, Any]:
    shown = {field: _shown(record.get(field)) for field in FIELDS}
    return {"id": shown["number"] or shown["sys_id"], "title": shown["short_description"] or shown["number"],
            "kind": table, "status": shown["state"], "assignee": shown["assigned_to"], "customer": shown["caller_id"],
            "parent": shown["parent"],
            "created_at": _utc(record.get("opened_at")) or _utc(record.get("sys_created_on")),
            "updated_at": _utc(record.get("sys_updated_on")),
            "link": record.get("source_url"),
            "raw": {field: shown[field] for field in ("priority", "assignment_group") if shown[field]}}


async def servicenow_items(db: AsyncSession, request: SourceRequest) -> dict[str, Any]:
    query, table = request.query, str(request.settings.get("table") or "")
    if query.get("cursor") not in (None, ""):
        raise SourceContractError("source_query_invalid", f"ServiceNow answers one page of up to {PAGE} records.")
    if (kinds := query_kinds(query)) and table not in kinds:
        return {"items": []}
    answer = await connector_answer(db, request, LIST_TOOL, {
        "table": table, "query": encoded_query(query), "limit": min(query["limit"], PAGE), "fields": ",".join(FIELDS),
        "display_value": "all"})
    records = [record for record in answer.get("records") or [] if isinstance(record, dict)]
    return {"items": [_item(record, table) for record in records]}


__all__ = ["encoded_query", "servicenow_items", "servicenow_settings"]


def register(register_source) -> None:
    register_source("servicenow", servicenow_items, external=True, title="ServiceNow", settings=servicenow_settings,
                    lists="ServiceNow records of the connected table (incidents by default): state, assignee, caller")
