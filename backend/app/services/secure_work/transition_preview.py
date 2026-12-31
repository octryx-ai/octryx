"""A transition is applied exactly as it was previewed."""

from __future__ import annotations

import hashlib
import json
from typing import Any

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import User, WorkItem, WorkItemWorkflowDefinition
from ...models.runtime.work_persistence_compat import PREVIEW_KEY, WRITES_KEY
from ...time_utils import ensure_utc
from .source_write_back import check_transition, write_effects
from .sync_policy import require_write_back
from .workflow_access import require_transition_access

CODE_PREVIEW_STALE = "preview_stale"
CODE_WORKFLOW_INACTIVE = "workflow_inactive"


def require_active(workflow: WorkItemWorkflowDefinition) -> None:
    # A deactivated workflow neither previews nor applies.
    if not workflow.is_active:
        raise HTTPException(
            status_code=409,
            detail={"code": CODE_WORKFLOW_INACTIVE, "message": "The workflow is deactivated; activate it first"},
        )


def _effects_hash(workflow: WorkItemWorkflowDefinition, preview: dict[str, Any]) -> str:
    sync_preview = preview[PREVIEW_KEY]
    canonical = {
        "workflow_id": workflow.id,
        "workflow_updated_at": sync_preview["workflow_updated_at"],
        "work_item_id": preview.get("work_item_id"),
        "from_state": preview.get("from_state"),
        "to_state": preview.get("to_state"),
        WRITES_KEY: bool(sync_preview.get(WRITES_KEY)),
        "effects": sync_preview.get("effects") or [],
    }
    return hashlib.sha256(json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


async def _recheck_after_read(
    db: AsyncSession, *, item: WorkItem, workflow: WorkItemWorkflowDefinition, preview: dict[str, Any],
    user: User | None,
) -> None:
    # The remote read held no transaction: a move, a workflow edit or a revoked access may have landed meanwhile.
    if user is not None:
        await require_transition_access(db, user, workflow, item)
    # Columns, not a refresh, which would discard the caller's own unsaved changes.
    current = (await db.execute(select(WorkItem.work_state, WorkItem.project_id, WorkItem.source_key).where(
        WorkItem.id == item.id))).one_or_none()
    definition = (await db.execute(select(
        WorkItemWorkflowDefinition.is_active, WorkItemWorkflowDefinition.project_id,
        WorkItemWorkflowDefinition.updated_at).where(WorkItemWorkflowDefinition.id == workflow.id))).one_or_none()
    if (current is None or tuple(current) != (preview["from_state"], item.project_id, item.source_key)
            or definition is None or tuple(definition) != (True, workflow.project_id, workflow.updated_at)):
        raise _stale()


async def _require_same_binding(db: AsyncSession, item: WorkItem, workflow: WorkItemWorkflowDefinition) -> None:
    # Another active intake is no substitute: the source that answered is the one the item was bound to.
    await require_write_back(db, item.id, workflow.id)
    current = (await db.execute(select(WorkItem.sync_config_id, WorkItem.source_type, WorkItem.source_instance).where(
        WorkItem.id == item.id))).one_or_none()
    if current is None or tuple(current) != (item.sync_config_id, item.source_type, item.source_instance):
        raise _stale()


async def finish_preview(
    db: AsyncSession, *, item: WorkItem, workflow: WorkItemWorkflowDefinition, preview: dict[str, Any],
    user: User | None = None,
) -> None:
    # ``user``: whose access is checked again after the source answered; None skips the ACL as its caller did.
    sync_preview = preview[PREVIEW_KEY]
    writes = bool(sync_preview.get(WRITES_KEY))  # before the source's answer, which may withdraw it
    if writes:
        await _require_same_binding(db, item, workflow)
    await check_transition(db, item=item, preview=preview)
    await _recheck_after_read(db, item=item, workflow=workflow, preview=preview, user=user)
    if writes:
        await _require_same_binding(db, item, workflow)
    sync_preview["effects"] = write_effects(item, preview)
    updated = workflow.updated_at or workflow.created_at
    sync_preview["workflow_updated_at"] = ensure_utc(updated).isoformat() if updated else None
    sync_preview["effects_hash"] = _effects_hash(workflow, preview)


def _stale() -> HTTPException:
    return HTTPException(
        status_code=409,
        detail={
            "code": CODE_PREVIEW_STALE,
            "message": "The transition's effects changed or were not previewed; dry-run again and confirm them",
        },
    )


def require_previewed(preview: dict[str, Any], confirmed_hash: object) -> None:
    # The apply must send the hash of exactly this preview.
    if not isinstance(confirmed_hash, str) or confirmed_hash != preview[PREVIEW_KEY].get("effects_hash"):
        raise _stale()


__all__ = [
    "CODE_PREVIEW_STALE",
    "CODE_WORKFLOW_INACTIVE",
    "finish_preview",
    "require_active",
    "require_previewed",
]
