from __future__ import annotations

from typing import Any

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import User, WorkItem, WorkItemStateEvent, WorkItemWorkflowDefinition
from ...models.runtime.work_persistence_compat import PREVIEW_KEY, WRITES_KEY
from ...time_utils import utc_now
from ..access_control import require_existing_workspace
from ..workspace_access.private_workspace import outside_foreign_private
from .serializers import serialize_state_event, serialize_transition_preview, serialize_workflow_definition
from .source_write_back import source_label, will_write_source
from .sync_policy import SYNC_MODE_DRY_RUN, load_item_intake, sync_mode
from .tracker_drivers import execute_tracker_state_sync
from .transition_draft import build_transition_preview
from .transition_outcome import create_state_event, record_refused_transition, record_write_back, transition_audit
from .transition_preview import finish_preview, require_active, require_previewed
from .work_item_values import object_value
from .workflow_access import (
    WORKFLOW_NOT_FOUND,
    require_project_access,
    require_transition_access,
    require_workflow_access,
    require_workflow_scope,
    visible_project_ids,
)
from .workflow_lifecycle import transition_refusal, validate_mapping_keys
from .workflow_states import (
    DEFAULT_WORKFLOW_STATES,
    normalize_workflow_mappings,
    normalize_workflow_states,
    state_key,
    text_or_none,
)

DEFAULT_SYNC_POLICY = {
    "sync_mode": SYNC_MODE_DRY_RUN,
    "conflict_policy": "require_review",
}


async def create_workflow_definition(
    db: AsyncSession,
    *,
    current_user: User,
    payload: dict[str, Any],
) -> dict[str, Any]:
    project_id = text_or_none(payload.get("project_id"))
    await require_existing_workspace(db, current_user.id, project_id)
    await require_project_access(db, current_user, project_id)
    name = str(payload.get("name") or "").strip()
    if not name:
        raise HTTPException(status_code=422, detail="name is required")
    states = normalize_workflow_states(payload.get("states"))
    validate_mapping_keys(payload.get("mappings"), states)  # never a silently dropped mapping
    mappings = normalize_workflow_mappings(payload.get("mappings"), states=states)
    row = WorkItemWorkflowDefinition(
        name=name[:220],
        description=str(payload.get("description") or "").strip() or None,
        project_id=project_id,
        states_json=states,
        mappings_json=mappings,
        sync_policy_json=_normalize_sync_policy(payload.get("sync_policy")),
        is_default=bool(payload.get("is_default", False)),
        is_active=bool(payload.get("is_active", True)),
        created_by=current_user.id,
        updated_by=current_user.id,
    )
    db.add(row)
    await db.flush()
    return serialize_workflow_definition(row)


async def get_workflow_definition(db: AsyncSession, workflow_id: str) -> WorkItemWorkflowDefinition:
    row = await db.get(WorkItemWorkflowDefinition, workflow_id)
    if row is None:
        raise HTTPException(status_code=404, detail=WORKFLOW_NOT_FOUND)
    return row


async def list_workflow_definitions(
    db: AsyncSession,
    *,
    project_id: str | None = None,
    include_inactive: bool = False,
    current_user: User | None = None,
) -> list[dict[str, Any]]:
    stmt = select(WorkItemWorkflowDefinition)
    if current_user is not None:
        # Global workflows and the caller's Workspaces only.
        scope = await visible_project_ids(db, current_user, project_id)
        if scope is None:
            stmt = stmt.where(outside_foreign_private(WorkItemWorkflowDefinition.project_id, current_user.id))
        else:
            stmt = stmt.where(
                WorkItemWorkflowDefinition.project_id.in_(scope) | WorkItemWorkflowDefinition.project_id.is_(None)
            )
    if project_id:
        stmt = stmt.where(WorkItemWorkflowDefinition.project_id == project_id)
    if not include_inactive:
        stmt = stmt.where(WorkItemWorkflowDefinition.is_active.is_(True))
    stmt = stmt.order_by(
        WorkItemWorkflowDefinition.is_default.desc(),
        WorkItemWorkflowDefinition.updated_at.desc(),
    )
    rows = (await db.execute(stmt)).scalars().all()
    return [serialize_workflow_definition(row) for row in rows]


async def dry_run_work_item_transition(
    db: AsyncSession,
    *,
    workflow_id: str,
    work_item_id: str,
    current_user: User,
    payload: dict[str, Any],
) -> dict[str, Any]:
    workflow = await get_workflow_definition(db, workflow_id)
    await require_workflow_access(db, current_user, workflow, change=False)  # another Workspace's: a missing one
    item = await _get_work_item(db, work_item_id)
    await require_transition_access(db, current_user, workflow, item)  # ACL (403), then scope (409)
    require_active(workflow)
    preview = build_transition_preview(work_item=item, workflow=workflow, payload=payload)
    if preview["valid"]:
        await finish_preview(db, item=item, workflow=workflow, preview=preview, user=current_user)
    event = create_state_event(
        item=item,
        workflow=workflow,
        current_user=current_user,
        payload=payload,
        preview=preview,
        dry_run=True,
    )
    db.add(event)
    db.add(transition_audit(current_user, item, workflow, preview, action="secure_work.transition_dry_run"))
    await db.flush()
    return {"preview": serialize_transition_preview(preview), "event": serialize_state_event(event)}


async def _confirmed_preview(
    db: AsyncSession, *, item: WorkItem, workflow: WorkItemWorkflowDefinition, payload: dict[str, Any],
    source_target: dict[str, Any] | None, user: User | None, bind_preview: bool,
) -> dict[str, Any]:
    require_active(workflow)
    preview = build_transition_preview(work_item=item, workflow=workflow, payload=payload)
    if not preview["valid"]:
        states = normalize_workflow_states(workflow.states_json)
        raise HTTPException(status_code=422, detail=transition_refusal(preview, states))
    sync = preview[PREVIEW_KEY]
    if source_target and sync["sync_back"] and not (sync["transition"] or sync["target_status"]):
        sync.update(source_target)
        sync[WRITES_KEY] = will_write_source(item, workflow, sync)
    await finish_preview(db, item=item, workflow=workflow, preview=preview, user=user)
    if bind_preview:
        require_previewed(preview, payload.get("effects_hash"))
    if preview["conflict"].get("has_conflict") and not bool(payload.get("allow_conflict")):
        label = source_label(item.source_type)
        raise HTTPException(status_code=409, detail=f"{label} changed after the Work Item was last synced")
    return preview


async def transition_work_item(
    db: AsyncSession,
    *,
    workflow_id: str,
    work_item_id: str,
    current_user: User,
    payload: dict[str, Any],
    bind_preview: bool = True,
    check_access: bool = True,
    source_target: dict[str, Any] | None = None,
    by_person: bool | None = None,
) -> dict[str, Any]:
    """Apply a transition; ``check_access`` False skips the user ACL, never the workflow's Workspace scope.
    ``by_person`` tells a source's write-back whether a person decided this transition."""
    workflow = await get_workflow_definition(db, workflow_id)
    if check_access:
        await require_workflow_access(db, current_user, workflow, change=False)  # another Workspace's: a missing one
    item = await _get_work_item(db, work_item_id)
    if check_access:
        await require_transition_access(db, current_user, workflow, item)  # ACL (403), then scope (409)
    else:
        require_workflow_scope(workflow, item)  # an internal flow point skips the ACL, never the scope
    try:
        preview = await _confirmed_preview(
            db, item=item, workflow=workflow, payload=payload, source_target=source_target,
            user=current_user if check_access else None, bind_preview=bind_preview)
        # Source first, local state second: a failed write-back must not leave the platform ahead of the source.
        person = bind_preview if by_person is None else by_person
        preview["applied_by"] = {"person": bool(person), "user_id": current_user.id}
        tracker_sync_result = await execute_tracker_state_sync(db, item=item, workflow=workflow, preview=preview)
        preview.pop("applied_by", None)
    except HTTPException as refusal:
        if refusal.status_code == 409 and bind_preview:  # a refused UI apply is on the timeline
            await record_refused_transition(db, item=item, workflow=workflow, current_user=current_user,
                                            to_state=state_key(payload.get("to_state")),
                                            reason=str(payload.get("reason") or "").strip(), refusal=refusal)
        raise
    record_write_back(item, tracker_sync_result)  # the source's resulting status and labels, right away
    if tracker_sync_result is not None:
        preview[PREVIEW_KEY] = {
            **preview[PREVIEW_KEY],
            "mode": _executed_mode(tracker_sync_result),
            WRITES_KEY: _executed_mode(tracker_sync_result) == "executed",
            "execution": tracker_sync_result,
        }
    event = create_state_event(item=item, workflow=workflow, current_user=current_user, payload=payload,
                               preview=preview, dry_run=False)
    item.work_state = preview["to_state"]
    item.updated_at = utc_now()
    db.add(event)
    db.add(transition_audit(current_user, item, workflow, preview, action="secure_work.transition_applied"))
    await db.flush()
    return {
        "item_id": item.id,
        "work_state": item.work_state,
        "preview": serialize_transition_preview(preview),
        "event": serialize_state_event(event),
    }


async def list_work_item_state_events(db: AsyncSession, work_item_id: str) -> list[dict[str, Any]]:
    stmt = (
        select(WorkItemStateEvent)
        .where(WorkItemStateEvent.work_item_id == work_item_id)
        .order_by(WorkItemStateEvent.created_at.desc())
        .limit(100)
    )
    return [serialize_state_event(row) for row in (await db.execute(stmt)).scalars().all()]


def _executed_mode(result: dict[str, Any]) -> str:
    status = str(result.get("status") or "")
    return status if status in ("no_driver", "proposed") else "executed"


async def _get_work_item(db: AsyncSession, work_item_id: str) -> WorkItem:
    item = await db.get(WorkItem, work_item_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Work Item not found")
    await load_item_intake(db, item)  # its intake's own sync_mode decides write-back (``sync_policy``)
    return item


def _normalize_sync_policy(value: Any) -> dict[str, Any]:
    given = object_value(value)
    policy = {**DEFAULT_SYNC_POLICY, **given}
    # Write-back is a double opt-in: only the explicit "execute" mode writes to the source, and even then only for
    # states whose mapping sets sync_back.
    policy["sync_mode"] = sync_mode(given) or SYNC_MODE_DRY_RUN
    return policy


__all__ = [
    "DEFAULT_SYNC_POLICY",
    "DEFAULT_WORKFLOW_STATES",
    "build_transition_preview",
    "create_workflow_definition",
    "dry_run_work_item_transition",
    "get_workflow_definition",
    "list_work_item_state_events",
    "list_workflow_definitions",
    "normalize_workflow_mappings",
    "normalize_workflow_states",
    "transition_work_item",
]
