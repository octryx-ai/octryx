"""An operator checks the remote target before releasing an uncertain write."""

from __future__ import annotations

from datetime import timedelta

from fastapi import HTTPException
from sqlalchemy import select

from ...models import AuditLog, WorkExternalAction, WorkItemStateEvent, WorkItemWorkflowDefinition
from ...time_utils import utc_now
from ..workspace_access.private_workspace import refuse_foreign_private
from .access import get_scoped_work_item, require_work_operator
from .external_actions import COMPLETED, DELIVERED, DISPATCHING, NOT_SENT, UNCERTAIN

# A worker may have crashed without being able to change its last state. Never recycle that slot on a timer.
MIN_INSPECTION_AGE = timedelta(minutes=30)


async def _authorized_item(db, user, item_id):
    await require_work_operator(db, user)
    item = await get_scoped_work_item(db, user, item_id)
    if item.project_id and await refuse_foreign_private(db, item.project_id, user.id):
        raise HTTPException(404, "Work Item not found")
    return item


def _summary(action):
    receipt = action.receipt if isinstance(action.receipt, dict) else {}
    return {
        "action_id": action.id,
        "target": action.target,
        "state": action.state,
        "from_state": receipt.get("from_state"),
        "to_state": receipt.get("to_state"),
        "steps": receipt.get("steps") if isinstance(receipt.get("steps"), dict) else {},
        "updated_at": action.updated_at.isoformat(),
    }


async def list_actions(db, *, user, item_id):
    item = await _authorized_item(db, user, item_id)
    actions = await db.scalars(select(WorkExternalAction).where(
        WorkExternalAction.work_item_id == item.id,
    ).order_by(WorkExternalAction.created_at.desc()).limit(100))
    return {"items": [_summary(row) for row in actions]}


def _complete_receipt(receipt):
    if not isinstance(receipt, dict) or not isinstance(receipt.get("steps", {}), dict):
        return False
    required = ("from_state", "to_state") if receipt.get("kind") == "worknote" else (
        "from_state", "to_state", "workflow_id",
    )
    return all(isinstance(receipt.get(key), str) and receipt[key].strip() for key in required)


async def _workflow_link(db, reference):
    # A receipt may name a mode instead of a stored definition: the event links only to a definition that exists.
    if await db.get(WorkItemWorkflowDefinition, reference):
        return reference, {}
    return None, {"unresolved_workflow_ref": reference}


async def reconcile_action(db, *, user, item_id, action_id, payload):
    item = await _authorized_item(db, user, item_id)
    action = await db.scalar(select(WorkExternalAction).where(
        WorkExternalAction.work_item_id == item.id, WorkExternalAction.id == action_id,
    ).with_for_update().execution_options(populate_existing=True))
    if action is None:
        raise HTTPException(404, "External action not found")
    if action.state == DISPATCHING and action.updated_at > utc_now() - MIN_INSPECTION_AGE:
        raise HTTPException(409, detail={"code": "external_action_in_progress"})
    if action.state not in (DISPATCHING, UNCERTAIN, DELIVERED):
        raise HTTPException(409, detail={"code": "external_action_closed"})
    outcome = payload.get("outcome")
    if outcome not in ("applied", "not_applied") or payload.get("verified_at_source") is not True:
        raise HTTPException(422, detail={"code": "external_action_verification_required"})
    receipt = action.receipt
    if not _complete_receipt(receipt):
        raise HTTPException(409, detail={"code": "external_action_receipt_incomplete"})
    accepted = "accepted" in receipt.get("steps", {}).values()
    if outcome == "not_applied" and (action.state == DELIVERED or accepted):
        raise HTTPException(409, detail={"code": "external_action_already_applied"})
    if receipt.get("kind") == "worknote":
        if outcome == "not_applied":
            await db.refresh(item, with_for_update=True)
            notes = list(item.source_fields_json.get("platform_notes", []))
            for index, note in enumerate(notes):
                if isinstance(note, dict) and note.get("worknote_action_id") == action.id:
                    notes[index] = {k: v for k, v in note.items()
                                    if k not in {"worknote_posted_at", "worknote_posted_by", "worknote_action_id"}}
                    item.source_fields_json = {**item.source_fields_json, "platform_notes": notes}
                    break
            else:
                raise HTTPException(409, detail={"code": "stale_work_item"})
    elif outcome == "applied":
        await db.refresh(item, with_for_update=True)
        if item.work_state != receipt["from_state"]:
            raise HTTPException(409, detail={"code": "stale_work_item"})
        workflow_id, evidence = await _workflow_link(db, receipt["workflow_id"])
        item.work_state = receipt["to_state"]
        item.updated_at = utc_now()
        db.add(WorkItemStateEvent(
            work_item_id=item.id, workflow_id=workflow_id, from_state=receipt["from_state"],
            to_state=item.work_state, actor_id=user.id, source="external_reconciliation",
            source_sync_preview_json={"action_id": action.id, "mode": "verified_at_source", **evidence},
        ))
    action.state = COMPLETED if outcome == "applied" else NOT_SENT
    action.active_item_id = None
    db.add(AuditLog(
        user_id=user.id, project_id=item.project_id, action="secure_work.external_action_reconciled",
        resource_type="work_item", resource_id=item.id, details={"action_id": action.id, "outcome": outcome},
    ))
    await db.flush()
    return _summary(action)
