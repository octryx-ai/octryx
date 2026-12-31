"""Building the versioned alert a workflow run keeps; ``workflow_run_contracts.run_alert`` reads it."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from ..inbound_alert_contracts import MAX_OCCURRENCES, iso_instant, parse_instant

ALERT_CONTEXT_VERSION = 1
DEFAULT_LOOKBACK_MINUTES = 30
MAX_LOOKBACK_MINUTES = 24 * 60
MAX_SUMMARY = 500
_TEXT_FIELDS = ("title", "status", "severity", "source_type", "reference")


def _aware(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def _lookback(value: Any) -> int:
    try:
        minutes = int(value)
    except (TypeError, ValueError):
        return DEFAULT_LOOKBACK_MINUTES
    return max(0, min(minutes, MAX_LOOKBACK_MINUTES))


def alert_window(alert: dict, *, lookback_minutes: int, now: datetime) -> dict:
    current = _aware(now)
    started = parse_instant((alert or {}).get("starts_at"))
    anchor = min(started, current) if started else current  # a start in the future never opens a future window
    start = anchor - timedelta(minutes=_lookback(lookback_minutes))
    end: datetime | None = None
    if str((alert or {}).get("status") or "") == "resolved":
        ended = parse_instant((alert or {}).get("ends_at"))
        end = max(min(ended, current), start) if ended else current
    return {"start": iso_instant(start), "end": iso_instant(end) if end else None}


def _occurrences(raw: Any) -> list[list[str]]:
    pairs = []
    for item in raw if isinstance(raw, list | tuple) else []:
        if isinstance(item, list | tuple) and len(item) == 2:
            pairs.append([str(item[0])[:64], str(item[1])[:40]])
    return pairs[:MAX_OCCURRENCES]


def alert_run_context(inbound_alert: dict, *, now: datetime) -> dict:
    inbound = inbound_alert if isinstance(inbound_alert, dict) else {}
    alert = inbound.get("alert") if isinstance(inbound.get("alert"), dict) else {}
    target = inbound.get("target") if isinstance(inbound.get("target"), dict) else None
    dedup = inbound.get("dedup") if isinstance(inbound.get("dedup"), dict) else None
    lookback = (target or {}).get("lookback_minutes", DEFAULT_LOOKBACK_MINUTES)
    labels = alert.get("common_labels") if isinstance(alert.get("common_labels"), dict) else {}
    context = {
        "v": ALERT_CONTEXT_VERSION,
        **{name: str(alert.get(name) or "")[:300] for name in _TEXT_FIELDS},
        "summary": str(alert.get("summary") or "")[:MAX_SUMMARY],
        "fingerprint": str(alert.get("fingerprint") or "")[:64],
        "occurrences": _occurrences(alert.get("occurrences")),
        "common_labels": {str(key): str(value) for key, value in labels.items()},
        "window": alert_window(alert, lookback_minutes=lookback, now=now),
        "target_id": str(target.get("id") or "") or None if target else None,
        "dedup": dict(dedup) if dedup else None,
        "test": bool(inbound.get("is_test")),
        "event_id": inbound.get("event_id"),
        "webhook_id": inbound.get("webhook_id"),
    }
    return {"alert": context, "alert_target": dict(target) if target else None}


__all__ = [
    "ALERT_CONTEXT_VERSION",
    "DEFAULT_LOOKBACK_MINUTES",
    "MAX_LOOKBACK_MINUTES",
    "alert_run_context",
    "alert_window",
]
