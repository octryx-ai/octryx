"""The closed tool set of a seat analysis session, by its MCP and its client names."""

from __future__ import annotations

from app import provider_policy

SUBMIT_TOOL = "work_item_analysis_submit"
# The read-only analysis tools of a seat analysis session, by their MCP name on the platform's server.
READ_TOOLS = (
    "knowledge_search",
    "knowledge_read",
    "work_item_context",
    *provider_policy.entries("SEAT_ANALYSIS_TOOLS"),
)
SESSION_TOOLS = (*READ_TOOLS, SUBMIT_TOOL)
# The launcher names the platform's MCP server ``octryx-knowledge`` (``octryx_claude.launch``).
CLIENT_TOOL_PREFIX = "mcp__octryx-knowledge__"
CLIENT_SESSION_TOOLS = frozenset(f"{CLIENT_TOOL_PREFIX}{name}" for name in SESSION_TOOLS)

__all__ = ["CLIENT_SESSION_TOOLS", "READ_TOOLS", "SESSION_TOOLS", "SUBMIT_TOOL"]
