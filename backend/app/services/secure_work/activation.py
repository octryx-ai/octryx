"""Check the stored item and its own intake before each external call."""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import WorkItem, WorkItemSyncConfig
from .intake import registry

CODE_ITEM_MISSING = "work_item_missing"
CODE_NATIVE = "work_item_native"
CODE_ADAPTER_MISSING = "work_adapter_missing"
CODE_UNBOUND = "work_binding_missing"
CODE_MISMATCH = "work_binding_mismatch"
CODE_INACTIVE = "work_intake_inactive"
CODE_WRITE_DISABLED = "work_write_back_disabled"
_NATIVE_SOURCE = "platform"

_REFUSALS = {
    CODE_ITEM_MISSING: ("denied", "The work item no longer exists."),
    CODE_NATIVE: ("denied", "A native work item has no source system."),
    CODE_ADAPTER_MISSING: ("needs_configuration", "No adapter for the item's source is installed."),
    CODE_UNBOUND: ("needs_configuration", "The item belongs to no Work intake; import it through an active intake."),
    CODE_MISMATCH: ("denied", "The item's Work intake serves another Workspace, provider or instance."),
    CODE_INACTIVE: ("needs_configuration", "The item's Work intake is deactivated."),
    CODE_WRITE_DISABLED: ("denied", "Write-back is not enabled for this item's Work intake."),
}


class WorkActivationError(HTTPException):
    def __init__(self, code: str) -> None:
        state, message = _REFUSALS[code]
        self.code = code
        super().__init__(status_code=409, detail={"state": state, "code": code, "message": message})


def _kind(row: Any) -> str:
    return str(getattr(row, "source_type", None) or "").strip().lower()


def binding_problem(item: Any, intake: Any) -> str | None:
    if item is None:
        return CODE_ITEM_MISSING
    if _kind(item) == _NATIVE_SOURCE:
        return CODE_NATIVE
    if registry.entry_of(_kind(item)) is None:
        return CODE_ADAPTER_MISSING
    # A historical row without an intake is never matched by guess; the next import through an active one binds it.
    if intake is None or not getattr(item, "sync_config_id", None):
        return CODE_UNBOUND
    project = getattr(item, "project_id", None)
    instance = getattr(item, "source_instance", None)
    if (not project or not instance or getattr(intake, "project_id", None) != project
            or getattr(intake, "source_instance", None) != instance or _kind(intake) != _kind(item)):
        return CODE_MISMATCH
    return None if getattr(intake, "is_active", None) is True else CODE_INACTIVE


async def _stored_binding(db: AsyncSession, item_id: str) -> tuple[Any, Any]:
    # Columns, not entities: a row the session already holds would hide a change another process committed.
    item = (await db.execute(select(
        WorkItem.project_id, WorkItem.source_type, WorkItem.source_instance, WorkItem.sync_config_id,
    ).where(WorkItem.id == item_id))).one_or_none()
    if item is None or not item.sync_config_id:
        return item, None
    intake = (await db.execute(select(
        WorkItemSyncConfig.project_id, WorkItemSyncConfig.source_type, WorkItemSyncConfig.source_instance,
        WorkItemSyncConfig.is_active, WorkItemSyncConfig.sync_options_json,
    ).where(WorkItemSyncConfig.id == item.sync_config_id))).one_or_none()
    return item, intake


async def inactive_reason(db: AsyncSession, item_id: str) -> str | None:
    return binding_problem(*await _stored_binding(db, item_id))


async def require_active_binding(db: AsyncSession, item_id: str) -> dict[str, Any]:
    item, intake = await _stored_binding(db, item_id)
    problem = binding_problem(item, intake)
    if problem is not None:
        raise WorkActivationError(problem)
    return dict(intake.sync_options_json or {})


__all__ = [
    "CODE_WRITE_DISABLED",
    "WorkActivationError",
    "binding_problem",
    "inactive_reason",
    "require_active_binding",
]
