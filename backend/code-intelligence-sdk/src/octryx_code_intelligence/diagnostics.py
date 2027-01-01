"""Bounded warning lists, with the counts that hold before the bound is applied."""

from __future__ import annotations

from collections.abc import Sequence
from typing import NamedTuple

_OMITTED = "warning limit reached; further warnings omitted"


class Diagnostics(NamedTuple):
    """Counts of one producer. ``warnings`` excludes the notice that replaces omitted messages.

    ``truncated`` only says that warning messages were omitted. ``incomplete`` says that input was
    not fully scanned, so the counts may be too low and zero is not verified.
    """

    unresolved: int
    warnings: int
    truncated: bool
    incomplete: bool = False


def cap_warnings(warnings: Sequence[str], limit: int, *, keep_last: bool = False) -> list[str]:
    """Return at most ``limit`` entries including the notice. ``keep_last`` retains the newest entry."""
    if len(warnings) <= limit:
        return list(warnings)
    if keep_last:
        return [*warnings[: limit - 2], _OMITTED, warnings[-1]]
    return [*warnings[: limit - 1], _OMITTED]


__all__ = ["Diagnostics", "cap_warnings"]
