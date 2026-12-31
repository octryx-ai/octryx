"""The per-activation MCP credential: each Workspace that switches on an image plugin with MCP servers gets its own
bearer token, shown once; only that Workspace's MCP calls carry it."""

from __future__ import annotations

import secrets
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import AuditLog, McpServerRegistration, PluginInstall, StoredSecret
from ...models.runtime.plugin_install import SCOPE_WORKSPACE
from ..mcp_server_registry_config import end_runtime
from ..plugin_install_reads.mcp_credential import (
    PURPOSE,
    TOOL,
    image_server,
    reveal_token,
    serving_activation,
    token_entry,
)
from ..plugin_install_reads.source import from_image
from ..secret import set_secret_value
from ..secret.release import drop_secret_entries

AUDIT_ISSUED = "plugin_install.mcp_token_issued"


def declares_mcp(row: PluginInstall) -> bool:
    contributes = dict(dict(row.manifest_json or {}).get("contributes") or {})
    return row.scope == SCOPE_WORKSPACE and from_image(row) and bool(contributes.get("mcp_servers"))


async def issue_token(db: AsyncSession, install: PluginInstall, actor_id: str) -> str:
    # A new entry, not an overwrite: its id is the credential's identity, so live sessions see the change.
    entry = await token_entry(db, install)
    if entry is not None:
        await drop_secret_entries(db, [entry])
        await end_activation_runtimes(db, install)
    token = secrets.token_urlsafe(32)
    await set_secret_value(db, tool_name=TOOL, field_name=install.id, project_id=install.workspace_id, value=token)
    db.add(AuditLog(user_id=actor_id, action=AUDIT_ISSUED, resource_type="plugin_install", resource_id=install.id,
                    project_id=install.workspace_id,
                    details={"plugin": install.plugin_key, "workspace_id": install.workspace_id,
                             "replaced": entry is not None}))
    await db.flush()
    return token


async def first_token(db: AsyncSession, install: PluginInstall, actor_id: str) -> str | None:
    # Activating an active plugin again never replaces a token the companion service already holds.
    if not declares_mcp(install) or await token_entry(db, install) is not None:
        return None
    return await issue_token(db, install, actor_id)


async def sync_mcp_token(db: AsyncSession, install: PluginInstall, active: bool) -> None:
    if active or not install.workspace_id:
        return
    entry = await token_entry(db, install)
    if entry is not None:
        await drop_secret_entries(db, [entry])
        await end_activation_runtimes(db, install)


async def installs_with_token(db: AsyncSession, install_ids: list[str]) -> set[str]:
    if not install_ids:
        return set()
    rows = await db.execute(select(StoredSecret.field_name).where(StoredSecret.tool_name == TOOL,
                                                                  StoredSecret.field_name.in_(install_ids)))
    return set(rows.scalars().all())


async def end_activation_runtimes(db: AsyncSession, install: PluginInstall) -> None:
    # A replaced or revoked token's sessions end now in this process; other replicas end theirs at their next check.
    from ...plugins.mcp.client import mcp_client_manager
    from ..mcp_activation_runtime import runtime_name

    for item in install.contributions_json or []:
        registration = await db.get(McpServerRegistration, item["id"]) if item.get("kind") == "mcp_server" else None
        if registration is not None and install.workspace_id:
            await end_runtime(mcp_client_manager, runtime_name(registration, install.workspace_id))


async def secret_flags(db: AsyncSession, rows: list[PluginInstall]) -> dict[str, dict[str, Any]]:
    from .events_secret import installs_with_secret

    ids = [row.id for row in rows]
    with_secret, with_token = await installs_with_secret(db, ids), await installs_with_token(db, ids)
    return {row.id: {"event_secret_set": row.id in with_secret,
                     **({"mcp_token_set": row.id in with_token} if declares_mcp(row) else {})} for row in rows}


__all__ = ["AUDIT_ISSUED", "PURPOSE", "TOOL", "declares_mcp", "end_activation_runtimes", "first_token", "image_server",
           "installs_with_token", "issue_token", "reveal_token", "secret_flags", "serving_activation",
           "sync_mcp_token", "token_entry"]
