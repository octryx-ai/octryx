"""ServiceNow encoded queries: the Table API side of the record limit (``servicenow_record_limit``), and the check that
a query can only narrow. The server-side condition is a superset; each record is also checked exactly client-side."""

from __future__ import annotations

import re

from .servicenow_record_limit import MODE_ANY, NOTHING, LimitField, RecordLimit, ValueLimit

MAX_QUERY_CHARS = 500
_ORDER = re.compile(r"^ORDERBY(DESC)?[a-z][a-z0-9_.]*$")
_CONDITION = re.compile(r"^[a-z][a-z0-9_.]*")
_OR_CONDITION = re.compile(r"^OR[a-z][a-z0-9_.]*")


class EncodedQueryError(ValueError):
    def __init__(self) -> None:
        super().__init__("an encoded query may only narrow the listing")


def validate_encoded_query(raw: object) -> str | None:
    if raw is None or (type(raw) is str and not raw.strip()):
        return None
    if type(raw) is not str or len(raw) > MAX_QUERY_CHARS or any(ord(ch) < 32 or ord(ch) == 127 for ch in raw):
        raise EncodedQueryError()
    query = raw.strip()
    if "javascript:" in query.lower():
        raise EncodedQueryError()
    for index, segment in enumerate(query.split("^")):
        if _CONDITION.match(segment):
            continue
        if index > 0 and _OR_CONDITION.match(segment):
            continue
        raise EncodedQueryError()
    return query


def _clause_parts(spec: LimitField, values: ValueLimit) -> list[str]:
    parts = [f"{spec.reference}IN{','.join(sorted(values.sys_ids))}"] if values.sys_ids else []
    parts.extend(f"{spec.walked}STARTSWITH{name}" for name in sorted(values.named_entries))
    return parts


def encoded_clause(limit: RecordLimit) -> str:
    # ``^OR`` binds to the condition before it and ``^`` ANDs.
    groups = [_clause_parts(spec, values) for spec, values in limit.lists()]
    if limit is NOTHING or not groups:
        return "sys_idISEMPTY^sys_idISNOTEMPTY"  # the fail-closed limit: a condition no record satisfies
    if limit.mode == MODE_ANY:
        return "^OR".join(part for parts in groups for part in parts)
    return "^".join("^OR".join(parts) for parts in groups)


def with_clause(query: str | None, limit: RecordLimit | None) -> str | None:
    if limit is None:
        return query
    return "^".join(part for part in (encoded_clause(limit), query) if part)


def widens(query: str | None) -> bool:
    # Anything but plain narrowing conditions (then sort-only ``ORDERBY`` segments) could escape the condition it is
    # ANDed after.
    segments = str(query or "").strip().split("^")
    while segments and _ORDER.match(segments[-1]):
        segments.pop()
    try:
        validate_encoded_query("^".join(segments))
    except EncodedQueryError:
        return True
    return False


__all__ = ["EncodedQueryError", "encoded_clause", "validate_encoded_query", "widens", "with_clause"]
