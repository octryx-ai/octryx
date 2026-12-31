"""The thinking levels a turn or an Agent Definition may name."""

from __future__ import annotations

VALID_THINKING_LEVELS = frozenset({"off", "light", "deep"})


def resolve_thinking_level(thinking_level: str) -> str:
    clean_level = str(thinking_level or "").strip()
    return clean_level if clean_level in VALID_THINKING_LEVELS else "light"


__all__ = ["VALID_THINKING_LEVELS", "resolve_thinking_level"]
