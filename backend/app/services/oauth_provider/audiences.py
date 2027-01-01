"""The resources the authorization server mints tokens for, besides the MCP default in ``tokens``."""

from __future__ import annotations

GATEWAY_AUDIENCE = "octryx-model-gateway"
# The device channel: only a grant bound to a registered device gets it, for a short token.
DEVICE_AUDIENCE = "octryx-device"
DEVICE_ACCESS_TOKEN_MINUTES = 15
# The knowledge MCP server's public path; its URL is a resource indicator (RFC 8707).
KNOWLEDGE_MCP_MOUNT_PATH = "/api/v1/mcp/knowledge-protocol"
KNOWLEDGE_MCP_STREAMABLE_PATH = "/mcp"

__all__ = [
    "DEVICE_ACCESS_TOKEN_MINUTES",
    "DEVICE_AUDIENCE",
    "GATEWAY_AUDIENCE",
    "KNOWLEDGE_MCP_MOUNT_PATH",
    "KNOWLEDGE_MCP_STREAMABLE_PATH",
]
