"""The order of chat threads: pinned first, then the newest activity."""

from datetime import datetime

from ...time_utils import ensure_utc

__all__ = ["sort_datetime_value", "thread_row_sort_key"]


def sort_datetime_value(value: datetime | None) -> float:
    normalized = ensure_utc(value)
    return normalized.timestamp() if normalized else 0.0


def thread_row_sort_key(row: dict) -> tuple[int, float]:
    activity = row.get("last_activity_at") or row.get("started_at")
    return (1 if bool(row.get("is_pinned")) else 0, sort_datetime_value(activity))
