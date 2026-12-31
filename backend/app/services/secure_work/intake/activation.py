"""An intake runs only while its stored configuration is active and belongs to the caller that runs it."""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException
from sqlalchemy import inspect, select
from sqlalchemy.ext.asyncio import AsyncSession

from ....models import Task, WorkItemSyncConfig
from .registry import GENERIC_SYNC_TASK_TYPE, entry_of
from .settings_check import intake_settings

CODE_NOT_ENABLED = "intake_not_enabled"
CODE_NOT_FOUND = "intake_not_found"
CODE_TASK_MISMATCH = "intake_task_mismatch"


def _refused(status: int, state: str, code: str, message: str) -> HTTPException:
    return HTTPException(status_code=status, detail={"state": state, "code": code, "message": message})


def _mismatch() -> HTTPException:
    return _refused(409, "refused", CODE_TASK_MISMATCH, "The intake does not belong to what asked to run it.")


async def _stored(db: AsyncSession, model: Any, row_id: str) -> Any | None:
    # Never the identity map: a queued run may hold a row another process has changed or deleted since.
    return (await db.execute(select(model).where(model.id == row_id)
                             .execution_options(populate_existing=True))).scalar_one_or_none()


async def open_intake(
    db: AsyncSession, config_id: str, *, source_type: str, project_id: str | None = None, dry_run: bool = False,
) -> tuple[WorkItemSyncConfig, tuple[Any, ...] | None]:
    # The settings first: a change between the two reads is then found after the source answered.
    settings = await intake_settings(db, config_id)
    row = await _stored(db, WorkItemSyncConfig, config_id)
    if row is None:
        raise _refused(404, "needs_configuration", CODE_NOT_FOUND, "The intake no longer exists.")
    if row.source_type != source_type or (project_id is not None and row.project_id != project_id):
        raise _mismatch()
    if not dry_run and not row.is_active:
        raise _refused(409, "needs_configuration", CODE_NOT_ENABLED, "Enable the intake before syncing it.")
    return row, settings


async def intake_of_task(db: AsyncSession, task: Task) -> WorkItemSyncConfig:
    state = inspect(task, raiseerr=False)
    if state is not None and state.persistent:
        task = await _stored(db, Task, task.id)
        if task is None:
            raise _mismatch()
    config_id = str((task.config or {}).get("sync_config_id") or "").strip()
    row = await _stored(db, WorkItemSyncConfig, config_id) if config_id else None
    if row is None:
        raise _refused(404, "needs_configuration", CODE_NOT_FOUND, "The intake no longer exists.")
    entry = entry_of(row.source_type)
    expected = {GENERIC_SYNC_TASK_TYPE, entry.task_type} if entry is not None else {GENERIC_SYNC_TASK_TYPE}
    if task.project_id != row.project_id or task.task_type not in expected:
        raise _mismatch()
    return (await open_intake(db, row.id, source_type=row.source_type, project_id=row.project_id))[0]


async def intake_is_active(db: AsyncSession, config_id: str) -> bool:
    return bool(await db.scalar(select(WorkItemSyncConfig.is_active).where(WorkItemSyncConfig.id == config_id)))


__all__ = ["CODE_NOT_ENABLED", "CODE_NOT_FOUND", "CODE_TASK_MISMATCH", "intake_is_active", "intake_of_task",
           "open_intake"]
