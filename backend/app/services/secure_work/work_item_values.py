"""Tracker-independent readers of stored Work item values."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import UTC, datetime
from typing import Any


def object_value(value: Any) -> dict[str, Any]:
    return dict(value) if isinstance(value, dict) else {}


def list_value(value: Any) -> list[Any]:
    return list(value) if isinstance(value, list) else []


def string_list(value: Any) -> list[str]:
    if isinstance(value, str):
        raw_values: Iterable[Any] = value.split(",")
    elif isinstance(value, (list, tuple, set)):
        raw_values = value
    else:
        return []
    values: list[str] = []
    for item in raw_values:
        normalized = str(item or "").strip()
        if normalized:
            values.append(normalized)
    return values


def optional_int(value: Any) -> int | None:
    if value in {None, ""} or isinstance(value, bool):
        return None
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return None
    return parsed if parsed >= 0 else None


def iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


__all__ = ["iso", "list_value", "object_value", "optional_int", "string_list"]


def blank_to_none(value: Any) -> str | None:
    normalized = str(value or "").strip()
    return normalized or None


def name_value(value: Any) -> str | None:
    if isinstance(value, dict):
        return blank_to_none(value.get("name") or value.get("value") or value.get("key") or value.get("id"))
    return blank_to_none(value)


def parse_datetime(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    # Persisted datetimes are naive UTC everywhere (utc_now); an offset-aware
    # source timestamp (some send local time with offset) is converted to UTC,
    # not just stripped, so staleness comparisons do not shift by the source
    # offset.
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone(UTC)
    return parsed.replace(tzinfo=None)


def organization_value(value: Any) -> dict[str, str] | None:
    # A customer organisation as {id, name}: the first of a list (a desk request may name several), a reference's
    # value and display value, or a bare name.
    if isinstance(value, list):
        return next((found for found in map(organization_value, value) if found), None)
    if isinstance(value, dict):
        found = {"id": value.get("id") or value.get("value"), "name": value.get("name") or value.get("display_value")}
    else:
        found = {"id": None, "name": value}
    kept = {key: text[:200] for key, raw in found.items() if (text := blank_to_none(raw))}
    return kept or None
