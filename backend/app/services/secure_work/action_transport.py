"""Persist the current effect before sending. The sending task holds no database connection."""

from __future__ import annotations

from fastapi import HTTPException
from sqlalchemy import select

from ...finish_write import finish_write
from ...models import SafeModeState, WorkExternalAction, WorkItem
from .external_actions import ACTION_KEY, DISPATCHING
from .sync_policy import require_write_back


async def checkpoint(db, step: str, status: int | None = None) -> None:
    if status is None:
        await _store(db, step, None)
    else:
        # The tracker has answered: a cancellation must not lose that evidence.
        await finish_write(_store(db, step, status))


async def _store(db, step: str, status: int | None) -> None:
    action_id = db.info.get(ACTION_KEY) if db is not None else None
    if not action_id:
        return
    action = await db.get(WorkExternalAction, action_id, populate_existing=True, with_for_update=True)
    if not action or action.state != DISPATCHING:
        raise HTTPException(409, detail={"code": "external_action_changed"})
    steps = dict(action.receipt.get("steps", {}))
    if status is None:
        workspace = await db.scalar(select(WorkItem.project_id).where(WorkItem.id == action.work_item_id))
        if await db.scalar(SafeModeState.blocking_query(workspace)):
            raise HTTPException(409, detail={"code": "emergency_stop"})
        # An earlier check may be long past: the intake can be switched off while the action waits.
        await require_write_back(db, action.work_item_id, action.receipt.get("workflow_id"))
        if step in steps:
            raise HTTPException(409, detail={"code": "external_action_duplicate"})
        steps[step] = "sending"
        db.info["work_write_started"] = True
    else:
        steps[step] = "accepted" if 200 <= status < 300 else "unconfirmed"
    action.receipt = {**action.receipt, "steps": steps}
    await db.commit()


async def send_effect(db, step, send, *args, **kwargs):
    await checkpoint(db, step)
    response = await send(*args, **kwargs)
    await checkpoint(db, step, response.status_code)
    return response


async def release_before_io(db) -> None:
    if db is not None and db.info.get(ACTION_KEY):
        await db.commit()
