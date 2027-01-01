"""Builds a tool from its parts; the tool interface and result type are ``app.tool_contracts.tool``."""

from __future__ import annotations

from typing import Any

from ..tool_contracts.tool import Tool, ToolCapabilitySnapshot, ToolResult, get_tool_capability_snapshot
from .tool_names import ToolName

# ── Defaults (fail-closed, mirrors TOOL_DEFAULTS in claude-code) ─────────────

_TOOL_DEFAULTS: dict[str, Any] = {
    "is_read_only": lambda: False,
    "is_concurrency_safe": lambda: False,
    "is_enabled": lambda: True,
}


def build_tool(
    *,
    name: ToolName | str,
    description: str,
    execute: Any,
    is_read_only: Any = None,
    is_concurrency_safe: Any = None,
    is_enabled: Any = None,
) -> Tool:
    class _BuiltTool:
        def __init__(self) -> None:
            self.name = name
            self.description = description
            self._execute = execute
            self._is_read_only = is_read_only or _TOOL_DEFAULTS["is_read_only"]
            self._is_concurrency_safe = is_concurrency_safe or _TOOL_DEFAULTS["is_concurrency_safe"]
            self._is_enabled = is_enabled or _TOOL_DEFAULTS["is_enabled"]

        async def execute(self, params: dict[str, Any], context: Any) -> ToolResult:
            return await self._execute(params, context)

        def is_read_only(self) -> bool:
            return self._is_read_only()

        def is_concurrency_safe(self) -> bool:
            return self._is_concurrency_safe()

        def is_enabled(self) -> bool:
            return self._is_enabled()

    return _BuiltTool()


__all__ = ["Tool", "ToolCapabilitySnapshot", "ToolResult", "build_tool", "get_tool_capability_snapshot"]
