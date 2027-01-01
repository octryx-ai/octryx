"""The setting that lets people generate a flow on their own seat: its key and how a stored value reads."""

from __future__ import annotations

from typing import Any

CONFIG_KEY = "flows.allow_seat_generation"


def shown_value(raw: Any) -> bool:
    # Unset is allowed; any stored value other than "true" keeps the seat closed rather than guessing.
    return raw is None or str(raw).strip().lower() == "true"


__all__ = ["CONFIG_KEY", "shown_value"]
