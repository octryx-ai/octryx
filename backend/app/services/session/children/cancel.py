"""Cancel a parent's children: queued ones never start, running ones are stopped and end ``cancelled``."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ....models import Approval, DeviceJob, Session
from ...session_contracts.child_limits import STATE_CANCELLED, STATE_QUEUED, STATE_RUNNING, STATE_STARTING
from ...session_contracts.child_tasks import children_of, set_task, task_state
from .slots import locked_parent, start_queued


async def cancel_children(db: AsyncSession, *, parent: Session, user_id: str,
                          session_ids: list[str] | None) -> dict[str, Any]:
    from ...devices.jobs import request_stop, thread_job

    parent = await locked_parent(db, parent.id) or parent
    children = await children_of(db, parent.id)
    unknown = sorted(set(session_ids or []) - {child.id for child in children})
    if unknown:
        return {"state": "needs_clarification", "reason": "child_session_unknown",
                "message": f"Not a child session of this session: {', '.join(unknown)}"}
    chosen = [child for child in children if session_ids is None or child.id in session_ids]
    cancelled, stopping = [], []
    # Queued ones first: a stopped child frees its slot, which must not start a sibling cancelled here.
    for child in chosen:
        if task_state(child) == STATE_QUEUED:
            set_task(child, state=STATE_CANCELLED)
            cancelled.append(child.id)
    for child in chosen:
        if task_state(child) not in (STATE_STARTING, STATE_RUNNING):
            continue
        set_task(child, cancel_requested=True)
        job = await thread_job(db, child.id)
        if job is not None and job.status in DeviceJob.BUSY_STATUSES:
            await request_stop(db, job, actor_id=user_id)
            stopping.append(child.id)
        else:  # its turn already ended and waits for an approval, which must not resume it
            set_task(child, state=STATE_CANCELLED)
            await _expire_approvals(db, child.id)
            cancelled.append(child.id)
    # A cancelled child waiting for an approval held a slot. The next one runs as the parent's owner, whoever cancels.
    await start_queued(db, parent.id, user_id=str(parent.user_id))
    return {"state": "cancelled", "cancelled": cancelled, "stopping": stopping}


async def _expire_approvals(db: AsyncSession, session_id: str) -> None:
    from ...approval.resolution_service import APPROVAL_STATUS_EXPIRED
    from ...workflow_runs.approvals import decide_pending_approval

    pending = await db.execute(select(Approval.id).where(Approval.session_id == session_id,
                                                         Approval.status == "pending"))
    for approval_id in pending.scalars().all():
        await decide_pending_approval(db, approval_id=approval_id, resolved_by=None, status=APPROVAL_STATUS_EXPIRED,
                                      reason="The child session was cancelled.")


__all__ = ["cancel_children"]
