"""A durable tracker receipt survives a lost response or rollback of the local work-item transition."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import uuid
from typing import Any

import httpx
from fastapi import HTTPException
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncSession
from sqlalchemy.orm import SessionTransactionOrigin

from ...db.core import independent_write_engine
from ...finish_write import finish_write
from ...models import SafeModeState, WorkExternalAction, WorkItem
from ...models.runtime.work_persistence_compat import PREVIEW_KEY
from .activation import WorkActivationError
from .sync_policy import require_write_back

logger = logging.getLogger(__name__)

DISPATCHING = "dispatching"
UNCERTAIN = "uncertain"
DELIVERED = "delivered"
COMPLETED = "completed"
NOT_SENT = "not_sent"
ACTION_KEY = "work_external_action"
_FIELDS = ("executed", "mode", "comment_posted", "labels_applied", "labels_failed",
           "transition_id", "transition_name", "resulting_status", "operation")


def _fingerprint(item, workflow, preview):
    sync = preview[PREVIEW_KEY]
    key = [item.project_id, item.id, item.source_type, item.source_instance, item.source_key,
           item.source_id, item.sync_config_id, workflow.id, preview["from_state"], preview["to_state"],
           sync["effects_hash"]]
    return hashlib.sha256(json.dumps(key, separators=(",", ":")).encode()).hexdigest()


def _pending(action):
    return HTTPException(409, detail={
        "code": "external_action_uncertain", "action_id": action.id, "state": action.state,
        "message": "Check the existing tracker action before attempting another write.",
    })


async def _open_action(own, item, fingerprint, work_state):
    active = await own.scalar(select(WorkExternalAction).where(WorkExternalAction.active_item_id == item.id))
    if active is None or (active.state == DELIVERED and active.fingerprint == fingerprint):
        return active
    if active.state == DELIVERED and active.receipt.get("from_state") not in (None, work_state):
        # The confirmed transition landed locally while the intake was off: keep the receipt, free the item.
        active.state, active.active_item_id = COMPLETED, None
        await own.flush()
        return None
    raise _pending(active)


async def _reserve(own, item, workflow, preview):
    fingerprint = _fingerprint(item, workflow, preview)
    current = await own.scalar(select(WorkItem).where(WorkItem.id == item.id).with_for_update())
    if current is None or current.work_state != preview["from_state"] or current.project_id != item.project_id:
        raise HTTPException(409, detail={"code": "stale_work_item", "message": "Reload the work item."})
    if active := await _open_action(own, item, fingerprint, current.work_state):
        return active
    # An internal resume builds a fresh preview from the state reached by the original commit.
    if current.work_state == preview["to_state"]:
        last = await own.scalar(select(WorkExternalAction).where(
            WorkExternalAction.work_item_id == item.id, WorkExternalAction.state == COMPLETED,
            WorkExternalAction.target == item.source_type,
        ).order_by(WorkExternalAction.created_at.desc()).limit(1))
        if last and last.receipt.get("workflow_id") == workflow.id and last.receipt["to_state"] == current.work_state:
            raise HTTPException(409, detail={"code": "external_action_completed", "action_id": last.id,
                                             "message": "This tracker transition has already completed."})
    # Reusing an existing receipt is local. Only a new reservation can start an external write.
    if await own.scalar(SafeModeState.blocking_query(item.project_id)):
        raise HTTPException(409, detail={"code": "emergency_stop", "message": "New work is stopped."})
    await require_write_back(own, item.id, workflow.id)
    action = WorkExternalAction(
        id=str(uuid.uuid4()), work_item_id=item.id, active_item_id=item.id,
        actor_id=preview["applied_by"]["user_id"], fingerprint=fingerprint, target=item.source_type,
        state=DISPATCHING, receipt={"from_state": preview["from_state"], "to_state": preview["to_state"],
                                      "workflow_id": workflow.id},
    )
    own.add(action)
    action_id = action.id
    try:
        await finish_write(own.commit())
    except asyncio.CancelledError:
        # The reservation may be stored, but no driver has run: nothing can have been sent.
        await finish_write(_withdraw(own, action_id))
        raise
    except IntegrityError:
        await own.rollback()
        existing = await own.scalar(select(WorkExternalAction).where(WorkExternalAction.active_item_id == item.id))
        if existing is None:
            raise
        raise _pending(existing) from None
    return action


async def _withdraw(own, action_id):
    await own.rollback()
    await own.execute(update(WorkExternalAction).where(
        WorkExternalAction.id == action_id, WorkExternalAction.state == DISPATCHING,
    ).values(state=NOT_SENT, active_item_id=None))
    await own.commit()


async def _record(own, action_id, state, result=None):
    # The lock keeps a concurrent operator decision from being overwritten.
    action = await own.get(WorkExternalAction, action_id, populate_existing=True, with_for_update=True)
    if action.state != DISPATCHING:
        raise _pending(action)
    action.state = state
    if state == NOT_SENT:
        action.active_item_id = None
    if result:
        action.receipt = {**action.receipt, "result": {key: result[key] for key in _FIELDS if key in result}}
    await own.commit()
    return action


async def _record_interrupted(own, action_id):
    try:
        await own.rollback()
        await _record(own, action_id, UNCERTAIN)
    except Exception:  # Boundary: the interruption itself must reach the caller, whatever the bookkeeping does.
        logger.exception("external_action_uncertain_not_recorded action_id=%s", action_id)


async def _dispatch(own, action, driver, item, workflow, preview):
    action_id = action.id
    own.info[ACTION_KEY] = action_id
    try:
        result = await driver(own, item=item, workflow=workflow, preview=preview)
    except HTTPException as exc:
        # Only an explicit local refusal before dispatch releases a slot automatically.
        if exc.status_code in {403, 404, 409, 422} and not own.info.get("work_write_started"):
            await finish_write(_record(own, action_id, NOT_SENT))
            raise
        await finish_write(_record(own, action_id, UNCERTAIN))
        raise
    except (httpx.HTTPError, TimeoutError):
        action = await finish_write(_record(own, action_id, UNCERTAIN))
        raise _pending(action) from None
    except (asyncio.CancelledError, Exception):  # Boundary: a driver defect must not leave the write "in progress".
        await finish_write(_record_interrupted(own, action_id))
        raise
    if not result or not result.get("executed"):
        if own.info.get("work_write_started"):
            raise _pending(await finish_write(_record(own, action_id, UNCERTAIN)))
        await finish_write(_record(own, action_id, NOT_SENT))
        return result
    await finish_write(_record(own, action_id, DELIVERED, result))
    return result


async def run_tracker_action(db: AsyncSession, *, driver, item, workflow, preview) -> dict[str, Any] | None:
    # A caller in an explicit transaction owns its commit. It must split before any irreversible operation.
    transaction = db.sync_session.get_transaction()
    if db.in_nested_transaction() or (transaction and transaction.origin != SessionTransactionOrigin.AUTOBEGIN):
        raise HTTPException(409, detail={"code": "external_action_requires_checkpoint"})
    # A confirmed tracker write is a durability boundary. No item state has changed at this point.
    await db.commit()
    bind = db.bind if isinstance(db.bind, AsyncConnection) else independent_write_engine(db.bind)
    async with AsyncSession(bind, expire_on_commit=False, join_transaction_mode="create_savepoint") as own:
        try:
            action = await _reserve(own, item, workflow, preview)
        except WorkActivationError as refused:
            if hasattr(workflow, "sync_policy_json"):
                raise
            # A move no workflow defines asks for no write-back: nothing was sent and the item moves locally.
            return {"status": refused.code}
        action_id = action.id
        if action.state == DELIVERED:
            result = action.receipt["result"]
        else:
            result = await _dispatch(own, action, driver, item, workflow, preview)
    if not result or not result.get("executed"):
        return result
    # Release the slot in the same transaction as the local event. A rollback leaves the receipt replayable.
    finished = await db.execute(update(WorkExternalAction).where(
        WorkExternalAction.id == action_id, WorkExternalAction.state == DELIVERED,
        WorkExternalAction.active_item_id == item.id,
    ).values(state=COMPLETED, active_item_id=None))
    if finished.rowcount != 1:
        raise HTTPException(409, detail={"code": "external_action_changed", "action_id": action_id})
    return {**result, "action_id": action_id}
