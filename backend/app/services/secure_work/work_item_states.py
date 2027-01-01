"""Source-neutral Work item states that every close path shares."""

from __future__ import annotations

CLOSED_STATE = "done"
TERMINAL_STATES = frozenset({CLOSED_STATE, "rejected"})

__all__ = ["CLOSED_STATE", "TERMINAL_STATES"]
