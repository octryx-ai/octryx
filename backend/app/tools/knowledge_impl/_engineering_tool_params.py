"""Read loosely typed tool arguments of the engineering knowledge tools into bounded values."""

from __future__ import annotations

from typing import Any


def text_param(params: dict[str, Any], name: str, default: str = "") -> str:
    return str(params.get(name) or default).strip()


def dict_param(params: dict[str, Any], name: str) -> dict[str, Any] | None:
    value = params.get(name)
    return value if isinstance(value, dict) else None


def list_param(value: Any) -> list[str]:
    if isinstance(value, str):
        return [item.strip() for item in value.split(",") if item.strip()]
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    return []


def bool_param(value: Any, *, default: bool) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "yes", "on"}


def bounded_int(value: Any, *, default: int, minimum: int, maximum: int) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        parsed = default
    return max(minimum, min(parsed, maximum))


__all__ = ["bool_param", "bounded_int", "dict_param", "list_param", "text_param"]
