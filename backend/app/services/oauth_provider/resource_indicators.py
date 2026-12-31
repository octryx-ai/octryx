"""RFC 8707 resource indicators accepted by the platform OAuth server."""

from __future__ import annotations

from .audiences import DEVICE_AUDIENCE, GATEWAY_AUDIENCE, KNOWLEDGE_MCP_MOUNT_PATH, KNOWLEDGE_MCP_STREAMABLE_PATH
from .flows import OAuthFlowError
from .resource import acceptable_mcp_audiences
from .tokens import DEFAULT_RESOURCE_AUDIENCE

INVALID_TARGET = "invalid_target"
_INVALID_TARGET_DESCRIPTION = "The requested resource is not served by this platform"


def resolve_resource_indicator(raw: str | None, *, issuer: str) -> str | None:
    value = (raw or "").strip()
    if not value:
        return None
    if value in (DEFAULT_RESOURCE_AUDIENCE, GATEWAY_AUDIENCE, DEVICE_AUDIENCE):
        return value
    mount_path, streamable_path = KNOWLEDGE_MCP_MOUNT_PATH, KNOWLEDGE_MCP_STREAMABLE_PATH
    mcp_audiences = acceptable_mcp_audiences(mount_path=mount_path, streamable_path=streamable_path)
    if value in mcp_audiences:
        return value
    if value == f"{issuer.rstrip('/')}{mount_path}{streamable_path}":
        return DEFAULT_RESOURCE_AUDIENCE
    raise OAuthFlowError(INVALID_TARGET, _INVALID_TARGET_DESCRIPTION)
