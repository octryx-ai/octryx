"""An intake's records are stored only under the settings they were read with."""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ....models import WorkItemSyncConfig

CODE_INTAKE_CHANGED = "intake_changed"
# Not ``updated_at``: taking the run lease moves it too.
_SETTINGS = (WorkItemSyncConfig.project_id, WorkItemSyncConfig.source_type, WorkItemSyncConfig.connection_id,
             WorkItemSyncConfig.is_active, WorkItemSyncConfig.filters_json, WorkItemSyncConfig.field_mapping_json,
             WorkItemSyncConfig.sync_options_json)


async def intake_settings(db: AsyncSession, config_id: str) -> tuple[Any, ...] | None:
    # Columns, not the loaded row: another session's change is seen and the caller's own row stays untouched.
    row = (await db.execute(select(*_SETTINGS).where(WorkItemSyncConfig.id == config_id))).one_or_none()
    return tuple(row) if row is not None else None


def intake_changed() -> HTTPException:
    return HTTPException(status_code=409, detail={
        "state": "refused", "code": CODE_INTAKE_CHANGED,
        "message": "The intake or its connection changed while its source was read; nothing was imported. "
                   "Run it again."})


async def require_unchanged_intake(db: AsyncSession, config_id: str, before: tuple[Any, ...] | None) -> None:
    if await intake_settings(db, config_id) != before:
        raise intake_changed()


__all__ = ["CODE_INTAKE_CHANGED", "intake_changed", "intake_settings", "require_unchanged_intake"]
