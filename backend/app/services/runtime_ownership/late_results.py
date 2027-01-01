"""Reopen an attempt the sweep closed as ownerless while its process still held the finished result."""

from __future__ import annotations

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import AuditLog, TaskQueueEntry, TaskRun
from .process_identity import current_process_id
from .task_runs import INTERRUPTION_ERRORS


async def lock_interrupted_attempt(
    db: AsyncSession, *, entry_id: str, run_id: str, generation: int,
) -> tuple[TaskRun, TaskQueueEntry] | None:
    # Queue before run, like every other settlement. The conditional update also takes SQLite's write lock.
    matched = await db.execute(
        update(TaskQueueEntry).where(
            TaskQueueEntry.id == entry_id, TaskQueueEntry.task_run_id == run_id,
            TaskQueueEntry.attempt_count == generation, TaskQueueEntry.status == "failed",
            TaskQueueEntry.assigned_to.is_(None), TaskQueueEntry.last_error.in_(INTERRUPTION_ERRORS),
        ).values(status=TaskQueueEntry.status).execution_options(synchronize_session=False)
    )
    if matched.rowcount != 1:
        return None
    run = await db.scalar(
        select(TaskRun).where(
            TaskRun.id == run_id, TaskRun.status == "error", TaskRun.error.in_(INTERRUPTION_ERRORS),
            TaskRun.owner_process_id == current_process_id(),
        ).with_for_update().execution_options(populate_existing=True)
    )
    if run is None:
        return None
    return run, await db.get(TaskQueueEntry, entry_id, populate_existing=True)


async def lock_still_interrupted(db: AsyncSession, run_id: str) -> bool:
    return await db.scalar(
        select(TaskRun.id).where(
            TaskRun.id == run_id, TaskRun.status == "error", TaskRun.error.in_(INTERRUPTION_ERRORS),
        ).with_for_update()
    ) is not None


async def replaced_since_interruption(db: AsyncSession, run: TaskRun) -> bool:
    return await db.scalar(
        select(TaskQueueEntry.id).join(TaskRun, TaskRun.id == TaskQueueEntry.task_run_id).where(
            TaskRun.task_id == run.task_id, TaskRun.id != run.id, TaskQueueEntry.queued_at >= run.completed_at,
        ).limit(1)
    ) is not None


def record_late_result(db: AsyncSession, run: TaskRun, entry: TaskQueueEntry, *, published: bool) -> None:
    db.add(AuditLog(
        user_id=run.started_by, project_id=entry.project_id, resource_type="task_run", resource_id=run.id,
        action="runtime.task_recovery",
        details={"trigger": "late_result", "decision": "late_result", "run_status": run.status,
                 "owner_process_id": run.owner_process_id, "entry_id": entry.id,
                 "generation": entry.attempt_count, "published": published},
    ))


__all__ = ["lock_interrupted_attempt", "lock_still_interrupted", "record_late_result", "replaced_since_interruption"]
