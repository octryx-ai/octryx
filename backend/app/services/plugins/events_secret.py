"""The per-install event secret: issued by a Workspace admin and shown once, kept in the secret store, gone when the
plugin is switched off in the Workspace (switching it on again needs a new one)."""

from __future__ import annotations

import secrets
from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import PluginInstall, StoredSecret
from ..secret import get_secret_entry, get_secret_value, set_secret_value
from ..secret.release import drop_secret_entries

TOOL = "plugin_events"
PURPOSE = "plugin_event_signature"


async def issue_secret(db: AsyncSession, install: PluginInstall) -> str:
    secret = secrets.token_urlsafe(32)
    await set_secret_value(db, tool_name=TOOL, field_name=install.id, project_id=install.workspace_id, value=secret)
    return secret


async def install_secret(db: AsyncSession, install: PluginInstall) -> str | None:
    return await get_secret_value(db, tool_name=TOOL, field_name=install.id, project_id=install.workspace_id,
                                  purpose=PURPOSE)


@dataclass(frozen=True, slots=True, repr=False)
class SecretRevision:
    row_id: str
    ciphertext: str = field(repr=False)
    expires_at: datetime | None


async def secret_revision(db: AsyncSession, install: PluginInstall, *, lock: bool = False) -> SecretRevision | None:
    # Compare storage revisions without a second plaintext reveal or a second audit transaction under lock.
    query = select(StoredSecret).where(StoredSecret.tool_name == TOOL, StoredSecret.field_name == install.id,
                                       StoredSecret.project_id == install.workspace_id)
    if lock:
        query = query.with_for_update(read=True)
    entry = (await db.execute(query.execution_options(populate_existing=True))).scalar_one_or_none()
    return SecretRevision(entry.id, entry.encrypted_value, entry.expires_at) if entry is not None else None


async def installs_with_secret(db: AsyncSession, install_ids: list[str]) -> set[str]:
    if not install_ids:
        return set()
    rows = await db.execute(select(StoredSecret.field_name).where(StoredSecret.tool_name == TOOL,
                                                                  StoredSecret.field_name.in_(install_ids)))
    return set(rows.scalars().all())


async def sync_event_secret(db: AsyncSession, install: PluginInstall, active: bool) -> None:
    if active or not install.workspace_id:
        return
    entry = await get_secret_entry(db, tool_name=TOOL, field_name=install.id, project_id=install.workspace_id)
    if entry is not None:
        await drop_secret_entries(db, [entry])


__all__ = ["PURPOSE", "TOOL", "SecretRevision", "install_secret", "installs_with_secret", "issue_secret",
           "secret_revision", "sync_event_secret"]
