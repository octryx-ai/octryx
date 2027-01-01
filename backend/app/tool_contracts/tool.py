"""The interface a tool implements, its result, and the capabilities it declares about itself."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable

from .tool_names import READONLY_TOOL_NAMES, ToolName


@dataclass(frozen=True)
class ToolResult:
    data: dict[str, Any]
    error: str | None = None
    new_messages: list[dict[str, Any]] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.error is None


@dataclass(frozen=True)
class ToolCapabilitySnapshot:
    is_read_only: bool
    is_concurrency_safe: bool
    is_enabled: bool


@runtime_checkable
class Tool(Protocol):
    name: ToolName | str
    description: str

    async def execute(self, params: dict[str, Any], context: Any) -> ToolResult:
        ...

    def is_read_only(self) -> bool:
        ...

    def is_concurrency_safe(self) -> bool:
        ...

    def is_enabled(self) -> bool:
        ...


def get_tool_capability_snapshot(tool: Any) -> ToolCapabilitySnapshot:
    tool_name = getattr(tool, "name", "")
    default_read_only = _tool_name_in_set(tool_name, READONLY_TOOL_NAMES)
    default_concurrency_safe = default_read_only
    return ToolCapabilitySnapshot(
        is_read_only=_read_tool_bool_capability(tool, "is_read_only", default_read_only),
        is_concurrency_safe=_read_tool_bool_capability(tool, "is_concurrency_safe", default_concurrency_safe),
        is_enabled=_read_tool_bool_capability(tool, "is_enabled", True),
    )


def _tool_name_in_set(name: Any, values: frozenset[ToolName]) -> bool:
    normalized = str(name or "").strip()
    if not normalized:
        return False
    try:
        return ToolName(normalized) in values
    except ValueError:
        return False


def _read_tool_bool_capability(tool: Any, capability_name: str, default: bool) -> bool:
    capability = getattr(tool, capability_name, None)
    if not callable(capability):
        return default
    try:
        return bool(capability())
    except Exception:
        # Catalog metadata must never widen privileges or break listing.
        return default


__all__ = ["Tool", "ToolCapabilitySnapshot", "ToolResult", "get_tool_capability_snapshot"]
