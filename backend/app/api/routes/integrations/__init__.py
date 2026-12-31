"""Other applications in a Workspace: their integrations and keys, the work they start (invocations), the events
plugins push and the MCP token a plugin's companion service checks."""

from fastapi import APIRouter

from . import (
    api_reference,
    invocations,
    openai_compat,
    plugin_events,
    plugin_mcp_token,
    workspace_catalog,
    workspace_integrations,
)

router = APIRouter()
router.include_router(workspace_integrations.router)
router.include_router(workspace_catalog.router)
router.include_router(invocations.router)
router.include_router(api_reference.router)
router.include_router(openai_compat.router)
router.include_router(plugin_events.router)
router.include_router(plugin_mcp_token.router)

__all__ = ["router"]
