"""The JQL of an incremental Jira read."""

from __future__ import annotations

from typing import Any

from .jira_filters import build_jira_query_preview


def incremental_jql(filters: dict[str, Any], minutes: int) -> str:
    custom = str(filters.get("jql") or "").strip()
    base = custom or build_jira_query_preview({**filters, "statuses": None})
    upper = base.upper()
    if "ORDER BY" in upper:
        base = base[:upper.index("ORDER BY")].strip()
    # Relative, evaluated by the source against its own clock: no time zone or clock skew moves the window
    window = f"updated >= -{minutes}m"
    return (f"({base}) AND {window}" if base else window) + " ORDER BY updated DESC"


__all__ = ["incremental_jql"]
