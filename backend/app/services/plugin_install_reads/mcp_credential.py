"""Which Workspace activation serves an image plugin's MCP server, and the token stored for that activation."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import PluginInstall, StoredSecret
from ...models.runtime.plugin_install import SCOPE_PLATFORM, SCOPE_WORKSPACE, STATUS_ACTIVE
from ..secret import get_secret_entry, get_secret_value
from .source import from_image

TOOL = "plugin_mcp"
PURPOSE = "plugin_mcp_credential"


def _serves(row: PluginInstall, registration_id: str) -> bool:
    return any(item.get("kind") == "mcp_server" and item.get("id") == registration_id
               for item in row.contributions_json or [])


async def image_server(db: AsyncSession, registration_id: str) -> bool:
    parts = (await db.execute(select(PluginInstall).where(PluginInstall.scope == SCOPE_PLATFORM))).scalars().all()
    return any(from_image(part) and _serves(part, registration_id) for part in parts)


async def serving_activation(db: AsyncSession, registration_id: str, workspace_id: str) -> PluginInstall | None:
    rows = (await db.execute(select(PluginInstall).where(
        PluginInstall.workspace_id == workspace_id, PluginInstall.scope == SCOPE_WORKSPACE,
        PluginInstall.status == STATUS_ACTIVE))).scalars().all()
    return next((row for row in rows if from_image(row) and _serves(row, registration_id)), None)


async def token_entry(db: AsyncSession, install: PluginInstall) -> StoredSecret | None:
    return await get_secret_entry(db, tool_name=TOOL, field_name=install.id, project_id=install.workspace_id)


async def reveal_token(db: AsyncSession, install: PluginInstall) -> str | None:
    return await get_secret_value(db, tool_name=TOOL, field_name=install.id, project_id=install.workspace_id,
                                  purpose=PURPOSE)


__all__ = ["PURPOSE", "TOOL", "image_server", "reveal_token", "serving_activation", "token_entry"]
