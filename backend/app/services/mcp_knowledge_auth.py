"""The Knowledge MCP access token's resource claim: the grant id and the bound Workspaces, as JSON."""

from __future__ import annotations

import json

from fastapi import HTTPException
from mcp.server.auth.provider import AccessToken
from mcp.server.fastmcp import Context


def access_token_resource(raw_resource: str | None) -> dict:
    if not raw_resource:
        return {}
    try:
        value = json.loads(raw_resource)
    except json.JSONDecodeError:
        return {}
    return value if isinstance(value, dict) else {}


def token_identity(ctx: Context | None) -> tuple[str, list[str] | None, str | None, tuple[str, ...]]:
    if ctx is None:
        raise HTTPException(status_code=401, detail="MCP request context is required")
    request = getattr(ctx.request_context, "request", None)
    scope = getattr(request, "scope", {}) if request is not None else {}
    authenticated_user = scope.get("user") if isinstance(scope, dict) else None
    access_token = getattr(authenticated_user, "access_token", None)
    if not isinstance(access_token, AccessToken):
        raise HTTPException(status_code=401, detail="MCP Bearer OAuth authentication is required")
    resource = access_token_resource(access_token.resource)
    bound = resource.get("bound_project_ids")
    bound_project_ids = None if bound is None else bound if isinstance(bound, list) else []
    grant_id = str(resource.get("grant_id") or "").strip() or None
    scopes = tuple(str(item) for item in access_token.scopes or [])
    return access_token.client_id, bound_project_ids, grant_id, scopes
