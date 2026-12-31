"""Reading the alert a workflow run carries in its context: the alert, its mapped target and its window."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from ..inbound_alert_contracts import parse_instant


def _context(run: Any) -> dict[str, Any]:
    context = getattr(run, "context", None)
    return context if isinstance(context, dict) else {}


def alert_of(run: Any) -> dict | None:
    alert = _context(run).get("alert")
    return alert if isinstance(alert, dict) else None


def alert_target_of(run: Any) -> dict | None:
    target = _context(run).get("alert_target")
    return target if isinstance(target, dict) else None


def alert_window_of(run: Any) -> tuple[datetime, datetime | None] | None:
    window = (alert_of(run) or {}).get("window")
    if not isinstance(window, dict):
        return None
    start = parse_instant(window.get("start"))
    if start is None:
        return None
    return start, parse_instant(window.get("end"))


__all__ = ["alert_of", "alert_target_of", "alert_window_of"]
