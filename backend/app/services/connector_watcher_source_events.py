from __future__ import annotations

import re
from typing import Any

from .secure_work.work_item_values import (
    blank_to_none,
    string_list,
)

WORK_ITEM_KEY_RE = re.compile(r"\b[A-Z][A-Z0-9]+-\d+\b")


def collect_work_item_keys(payload: dict[str, Any], *values: Any) -> list[str]:
    explicit = string_list(payload.get("work_item_keys"))
    keys = list(explicit)
    for value in values:
        if value is None:
            continue
        for match in WORK_ITEM_KEY_RE.findall(str(value)):
            keys.append(match)
    return unique_keys(keys)[:20]


def actor_name(value: Any) -> str | None:
    if isinstance(value, dict):
        return blank_to_none(
            value.get("displayName")
            or value.get("display_name")
            or value.get("name")
            or value.get("emailAddress")
        )
    return blank_to_none(value)


def unique_keys(values: list[str | None]) -> list[str]:
    unique: list[str] = []
    for value in values:
        if value and value not in unique:
            unique.append(value)
    return unique


__all__ = ["actor_name", "collect_work_item_keys", "unique_keys"]
