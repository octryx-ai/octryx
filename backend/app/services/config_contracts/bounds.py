"""Stored numbers as bounded values: an unreadable value is the default, any other stays inside its limits."""

from __future__ import annotations


def bounded_int(
    raw_value: str | None,
    *,
    default: int,
    minimum: int,
    maximum: int,
) -> int:
    try:
        parsed = int(str(raw_value or "").strip())
    except (TypeError, ValueError):
        parsed = default
    return max(minimum, min(parsed, maximum))


def bounded_float(
    raw_value: str | None,
    *,
    default: float,
    minimum: float,
    maximum: float,
) -> float:
    try:
        parsed = float(str(raw_value or "").strip())
    except (TypeError, ValueError):
        parsed = default
    return round(max(minimum, min(parsed, maximum)), 4)


__all__ = ["bounded_float", "bounded_int"]
