"""A Workspace's connector configuration: its merged tool entries plus the routes of its named connections."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from .named_connections.routes_model import NAMED_CONNECTIONS_KEY
from .named_connections.unbound_default import apply_defaults
from .named_connections.workspace_routes import workspace_routes
from .tool_config import merge_tool_entries


async def merge_tool_configs_into_project_config(db: AsyncSession, project_id: str | None, config: dict) -> dict:
    merged = await merge_tool_entries(db, project_id, config)
    merged.pop(NAMED_CONNECTIONS_KEY, None)
    if not project_id:
        return merged
    # Secrets are resolved per call, for the one connection that serves it (tool_routing.py).
    routes = await workspace_routes(db, project_id, secrets=False)
    if routes.defaults:
        merged = await apply_defaults(db, merged, routes)
    if routes.connections or routes.defaults or routes.ambiguous:
        merged[NAMED_CONNECTIONS_KEY] = routes
    return merged


__all__ = ["merge_tool_configs_into_project_config"]
