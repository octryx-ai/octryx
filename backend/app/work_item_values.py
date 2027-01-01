"""Shared Work deadline contract. Dates have no clock, instants must include an offset."""

from __future__ import annotations

import re
from datetime import UTC, date, datetime, timedelta
from typing import Any


def normalize_deadline(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    try:
        if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
            return date.fromisoformat(value).isoformat()
        if not re.fullmatch(r"\d{4}-\d\d-\d\d[T ]\d\d:\d\d(:\d\d(\.\d{1,6})?)?(Z|[+-]\d\d:[0-5]\d)", value):
            return None
        return datetime.fromisoformat(value).astimezone(UTC).isoformat()
    except (ValueError, OverflowError):
        return None


def stored_deadline(fields: Any) -> str | None:
    if not isinstance(fields, dict):
        return None
    raw = fields.get("raw")
    issue = raw.get("fields") if isinstance(raw, dict) else None
    source_deadline = issue.get("duedate") if isinstance(issue, dict) else None
    return normalize_deadline(fields.get("due_at") or source_deadline)


def urgency(due: str | None, now: datetime, window: timedelta) -> str | None:
    if not due:
        return None
    if len(due) == 10:
        day = date.fromisoformat(due)
        if day < now.date():
            return "overdue"
        return "due_soon" if day <= now.date() + window else None
    instant = datetime.fromisoformat(due)
    if instant < now:
        return "overdue"
    return "due_soon" if instant <= now + window else None

TERMINAL_WORK_STATES = {"done", "completed", "cancelled", "canceled", "rejected", "superseded"}

TERMINAL_STATES = frozenset({"done", "rejected", "cancelled", "canceled", "closed", "resolved", "superseded"})
