"""The fixed reasons of an MCP server access denial. The access policy answers with them and the audit vocabulary
derives its actions from them, so a reason value is stored data and must not change."""

from __future__ import annotations

REASON_MISSING_SERVER_NAME = "missing_server_name"
REASON_MCP_SERVER_OFF = "classification_mcp_server_off"
REASON_SERVER_DEACTIVATED = "explicit_server_deactivation"
REASON_SERVER_NOT_ACTIVE = "mcp_server_not_active_for_project"
DENIAL_REASONS = frozenset({REASON_MISSING_SERVER_NAME, REASON_MCP_SERVER_OFF, REASON_SERVER_DEACTIVATED,
                            REASON_SERVER_NOT_ACTIVE})

__all__ = [
    "DENIAL_REASONS",
    "REASON_MCP_SERVER_OFF",
    "REASON_MISSING_SERVER_NAME",
    "REASON_SERVER_DEACTIVATED",
    "REASON_SERVER_NOT_ACTIVE",
]
