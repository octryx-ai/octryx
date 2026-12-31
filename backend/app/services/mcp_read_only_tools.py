"""The check that a tool only reads, applied when a tool table of the Knowledge MCP is built."""

from __future__ import annotations

from app.tool_contracts.metadata import get_tool_definition_metadata


def require_read_only(tool_name: str) -> None:
    metadata = get_tool_definition_metadata(tool_name)
    if metadata.risk != "read" or metadata.mutates_state or metadata.change_only:
        raise ValueError(f"MCP connector tools must be read-only: {tool_name}")


__all__ = ["require_read_only"]
