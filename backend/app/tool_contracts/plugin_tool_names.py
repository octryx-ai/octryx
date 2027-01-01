"""Which tool names a plugin may use: none that a built-in tool or a dynamically dispatched tool kind owns."""

from __future__ import annotations

from .catalog import BUILT_IN_TOOL_NAMES

#: A name starting with one of these is dispatched to an MCP server, a REST operation, a database query or a flow.
RESERVED_DYNAMIC_TOOL_PREFIXES = ("mcp__", "rest__", "database_tool_", "run_flow_")


def plugin_tool_name_key(tool_name: str) -> str:
    # Two plugin tool names with the same key are the same name: they differ in letter case only.
    return tool_name.casefold()


_BUILT_IN_KEYS = frozenset(plugin_tool_name_key(name) for name in BUILT_IN_TOOL_NAMES)


def plugin_tool_name_refusal(tool_name: object) -> str | None:
    # Why a plugin may not use this tool name, or None when it may.
    if not isinstance(tool_name, str) or not tool_name or tool_name != tool_name.strip():
        return "is not a non-empty name without surrounding spaces"
    key = plugin_tool_name_key(tool_name)
    if key in _BUILT_IN_KEYS:
        return "is reserved for a built-in tool"
    if key.startswith(RESERVED_DYNAMIC_TOOL_PREFIXES):
        return "starts with a prefix reserved for dynamic tools"
    return None


__all__ = ["RESERVED_DYNAMIC_TOOL_PREFIXES", "plugin_tool_name_key", "plugin_tool_name_refusal"]
