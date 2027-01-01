"""The governed route of one model call, as the driver names it and the content enforcement reads it."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True, slots=True)
class GovernedContentRoute:
    admission: Any
    entry: Any
    admit: Callable[[str], Any]


__all__ = ["GovernedContentRoute"]
