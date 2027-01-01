"""Workflow event emitted by a verified issue-change webhook."""

from collections.abc import Mapping
from typing import Any

SOURCE = "jira_change"
EVENT = "jira.changed"
TITLE = "A Jira issue changes (webhook)"
SUBJECT = "ticket"
FILTERS = ("status", "text")


def read(payload: Any) -> tuple[str, str, dict[str, Any]] | None:
    if not isinstance(payload, Mapping):
        return None
    key = str(payload.get("key") or "").strip()[:80]
    if not key:
        return None
    return EVENT, key, {
        "id": key,
        "title": str(payload.get("summary") or "").strip()[:300] or key,
        "status": str(payload.get("status") or "").strip()[:80],
        "link": str(payload.get("url") or payload.get("link") or "").strip()[:500],
    }
