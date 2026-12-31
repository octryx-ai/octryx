"""The runs of an Action: start one now, list the recent ones and cancel one together with its chat sessions."""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ....models import Session as AgentSession
from ....models import Task, TaskQueueEntry, TaskRun
from ._admin_task_stats import run_chronology_order
from ._queue_wait_reason import queue_wait_reason

__all__ = ["cancel_task_run", "list_task_runs", "trigger_task"]


async def trigger_task(*, task_id: str, db: AsyncSession) -> dict[str, Any]:
    task = (await db.execute(select(Task).where(Task.id == task_id))).scalars().first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    from ....runtime_lifecycle import get_task_scheduler

    return await get_task_scheduler().run_task_now(task_id)


async def list_task_runs(db: AsyncSession, *, task_id: str) -> list[dict[str, Any]]:
    result = await db.execute(
        select(TaskRun, TaskQueueEntry)
        .join(Task, Task.id == TaskRun.task_id)  # a run is as visible as its Task (the Workspace read filter)
        .outerjoin(TaskQueueEntry, TaskQueueEntry.task_run_id == TaskRun.id)
        .where(TaskRun.task_id == task_id)
        # The same chronology as the Action summary's "last run", with its tie rule.
        .order_by(*run_chronology_order())
        .limit(30)
    )
    runs = result.all()
    payloads: list[dict[str, Any]] = []
    for run, queue_entry in runs:
        duration = None
        if run.started_at and run.completed_at:
            duration = (run.completed_at - run.started_at).total_seconds()
        payloads.append(
            {
                "id": run.id,
                "task_id": run.task_id,
                "session_id": run.session_id,
                "status": run.status,
                "started_by": run.started_by,
                "started_at": run.started_at.isoformat() if run.started_at else None,
                "completed_at": run.completed_at.isoformat() if run.completed_at else None,
                "error": run.error,
                "duration_seconds": duration,
                "steps_log": run.steps_log or [],
                "queue_priority": queue_entry.priority if queue_entry else None,
                "queue_status": queue_entry.status if queue_entry else None,
                "queue_required_domain": queue_entry.required_domain if queue_entry else None,
                "queue_assigned_to": queue_entry.assigned_to if queue_entry else None,
                "queued_at": queue_entry.queued_at.isoformat() if queue_entry and queue_entry.queued_at else None,
                "queue_started_at": (
                    queue_entry.started_at.isoformat() if queue_entry and queue_entry.started_at else None
                ),
                "estimated_wait_seconds": queue_entry.estimated_wait_seconds if queue_entry else None,
                # A fixed safe code while the run is still waiting, never the raw last_error.
                "queue_wait_reason": queue_wait_reason(run.status, queue_entry),
            }
        )
    return payloads


async def cancel_task_run(db: AsyncSession, *, task_id: str, run_id: str) -> dict[str, Any]:
    task_run = (
        (await db.execute(select(TaskRun).where(TaskRun.id == run_id, TaskRun.task_id == task_id))).scalars().first()
    )
    if not task_run:
        raise HTTPException(status_code=404, detail="Run not found")

    from ...session.task_cancellation import cancel_active_run

    changed = await cancel_active_run(db, task_run)
    result_status = task_run.status
    await db.commit()
    if not changed:
        return {"status": result_status}
    if task_run.session_id:
        from ...session.tree_cleanup import collect_session_descendants

        session_ids = await collect_session_descendants(db, task_run.session_id)
        sessions = (await db.execute(select(AgentSession).where(AgentSession.id.in_(session_ids)))).scalars().all()
        for session in sessions:
            if session.status not in ("archived",):
                session.status = "cancelled"
        await db.commit()
    from ....runtime_lifecycle import find_task_scheduler

    scheduler = find_task_scheduler()
    if scheduler is not None and getattr(scheduler, "_running_task_run_ids", {}).get(task_id, run_id) == run_id:
        scheduler.cancel_task(task_id)
    return {"status": "cancelled"}
