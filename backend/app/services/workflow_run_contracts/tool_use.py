"""One tool use as evidence of a workflow check."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True, slots=True)
class ToolUse:
    name: str
    succeeded: bool
    result: Any = None
    params: Any = None
    call_id: str = ""  # Persisted server ToolCall identity, carried only by trusted history writers.


__all__ = ["ToolUse"]
