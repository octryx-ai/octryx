"""How a mirrored MCP tool is stored: its capability kind, the values a new or changed mirror starts with, the canonical
server name and the persisted keys derived from it."""

from __future__ import annotations

from typing import Any

MCP_CAPABILITY_KIND = "mcp_capability"
MCP_CAPABILITY_SOURCE_ENTITY_TYPE = "mcp_server_tool"
DEFAULT_MCP_CAPABILITY_RISK = "unknown"
# A capability whose mirrored argument contract changed stays denied until an
# admin reviews it, so drift can never widen an already approved contract.
MCP_CAPABILITY_REVIEW_STATE_NEEDS_REVIEW = "needs_review"


# Casefolded like ``mcp_access_policy``, so mirror, index and lookup agree on one server.
def normalized_mcp_server_name(server_name: Any) -> str:
    return str(server_name or "").strip().casefold()


def mcp_capability_binding_key(server_name: str, tool_name: str) -> str:
    return f"mcp-capability:{normalized_mcp_server_name(server_name)}:{str(tool_name or '').strip()}"


def mcp_capability_subject_key(server_name: str, tool_name: str) -> str:
    # Shared by every execution path.
    return f"mcp__{normalized_mcp_server_name(server_name)}__{str(tool_name or '').strip()}"


__all__ = [
    "DEFAULT_MCP_CAPABILITY_RISK",
    "MCP_CAPABILITY_KIND",
    "MCP_CAPABILITY_REVIEW_STATE_NEEDS_REVIEW",
    "MCP_CAPABILITY_SOURCE_ENTITY_TYPE",
    "mcp_capability_binding_key",
    "mcp_capability_subject_key",
    "normalized_mcp_server_name",
]
