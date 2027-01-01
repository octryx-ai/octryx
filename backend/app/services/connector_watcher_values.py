"""The one rule for absent values in the normalized records of connector watcher events."""

from __future__ import annotations

from typing import Any


def without_empty_values(record: dict[str, Any]) -> dict[str, Any]:
    # False and 0 are answers of the provider and stay.
    return {key: current for key, current in record.items() if current not in (None, "", [], {})}
