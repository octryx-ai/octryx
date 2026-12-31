"""The extra Knowledge MCP tools with a handler of their own: the sources listing and answer feedback."""

from __future__ import annotations

from typing import Any

from .mcp_extra_knowledge import mcp_knowledge_feedback, mcp_knowledge_sources

READ_SCOPE = "knowledge:read"
WRITE_SCOPE = "knowledge:write"

EXTRA_HANDLER_MCP_TOOLS: dict[str, tuple[Any, str]] = {
    "knowledge_sources": (mcp_knowledge_sources, READ_SCOPE),
    "knowledge_feedback": (mcp_knowledge_feedback, WRITE_SCOPE),
}

__all__ = ["EXTRA_HANDLER_MCP_TOOLS"]
