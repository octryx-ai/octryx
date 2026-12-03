"""What a plugin install contributes follows its switch: on in a Workspace, its sources, MCP servers, workflows and
roles are on there; off, they are off, and its event secret and MCP token are gone."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from ...models import FlowDefinition, McpServerRegistration
from ...models.runtime.plugin_install import PluginInstall
from ...models.runtime.work_role_model import WorkRole


async def switch_contributions(db: AsyncSession, row: PluginInstall, active: bool, *,
                               actor_id: str | None = None) -> None:
    from ...plugins.mcp.client import mcp_client_manager
    from ..mcp_server_registry_config import end_registration_runtimes
    from ..mcp_workspace_allow import set_workspace_server
    from .events_secret import sync_event_secret
    from .mcp_credential import sync_mcp_token
    from .source_capabilities import sync_source_capabilities

    await sync_source_capabilities(db, row, active)
    await sync_event_secret(db, row, active)
    await sync_mcp_token(db, row, active)
    for item in row.contributions_json or []:
        if item["kind"] == "mcp_server" and row.workspace_id and actor_id and not item.get("created"):
            if await db.get(McpServerRegistration, item["id"]) is not None:
                await set_workspace_server(db, workspace_id=row.workspace_id, server_id=item["id"],
                                           allowed=active and not item.get("dropped"), actor_id=actor_id)
        if not item.get("created"):
            continue
        model = {"workflow": FlowDefinition, "role": WorkRole, "mcp_server": McpServerRegistration}.get(item["kind"])
        target = await db.get(model, item["id"]) if model is not None else None
        if target is not None:
            target.is_active = active and not item.get("dropped")
        if isinstance(target, McpServerRegistration) and not target.is_active:
            await end_registration_runtimes(mcp_client_manager, target.id)


__all__ = ["switch_contributions"]
