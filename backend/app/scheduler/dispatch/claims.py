"""One conditional transition for direct, local and worker-backed queue claims."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ...db.core import ensure_savepoint_transaction
from ...models import AgentWorker, TaskQueueEntry, TaskRun
from ...services.runtime_ownership.process_identity import current_process_id
from ...services.worker_pool.state import require_worker_slot, reserve_worker_slot
from ...time_utils import utc_now


@dataclass(frozen=True)
class QueueClaim:
    entry_id: str
    run_id: str
    generation: int
    worker_id: str | None


async def claim_run(db: AsyncSession, run_id: str, *, entry: TaskQueueEntry | None = None,
                    worker_id: str | None = None) -> QueueClaim | None:
    await ensure_savepoint_transaction(db)
    now = utc_now()
    pending = update(TaskQueueEntry).where(
        TaskQueueEntry.task_run_id == run_id, TaskQueueEntry.status == "pending",
        TaskQueueEntry.started_at.is_(None), TaskQueueEntry.completed_at.is_(None),
    )
    if entry is not None:
        pending = pending.where(TaskQueueEntry.id == entry.id, TaskQueueEntry.attempt_count == entry.attempt_count)
    async with db.begin_nested() as savepoint:
        row = (await db.execute(
            pending.values(status="in_progress", assigned_to=worker_id, assigned_at=now, started_at=now,
                           last_heartbeat=now, last_error=None,
                           attempt_count=func.coalesce(TaskQueueEntry.attempt_count, 0) + 1)
            .returning(TaskQueueEntry.id, TaskQueueEntry.attempt_count, TaskQueueEntry.priority)
            .execution_options(synchronize_session=False)
        )).one_or_none()
        if row is None:
            return None
        started = await db.execute(
            update(TaskRun).where(TaskRun.id == run_id, TaskRun.status == "queued", TaskRun.completed_at.is_(None))
            .values(status="running", started_at=func.coalesce(TaskRun.started_at, now),
                    owner_process_id=current_process_id()).execution_options(synchronize_session=False)
        )
        if started.rowcount != 1 or (
            worker_id is not None and not await reserve_worker_slot(db, worker_id, row.priority)
        ):
            await savepoint.rollback()
            return None
    return QueueClaim(row.id, run_id, row.attempt_count, worker_id)


async def owns_claim(db: AsyncSession, claim: QueueClaim, task_id: str) -> bool:
    return await db.scalar(
        select(TaskQueueEntry.id).join(TaskRun, TaskRun.id == TaskQueueEntry.task_run_id).where(
            TaskQueueEntry.id == claim.entry_id, TaskQueueEntry.task_run_id == claim.run_id,
            TaskQueueEntry.attempt_count == claim.generation, TaskQueueEntry.assigned_to == claim.worker_id,
            TaskQueueEntry.status == "in_progress", TaskQueueEntry.completed_at.is_(None),
            TaskRun.task_id == task_id, TaskRun.status == "running", TaskRun.completed_at.is_(None),
        )
    ) is not None


async def claim_worker_assignment(
    db: AsyncSession, *, worker: AgentWorker, queue_entry: TaskQueueEntry, task_run: TaskRun,
) -> QueueClaim | None:
    if queue_entry.status != "pending":
        return None
    require_worker_slot(worker)
    claim = await claim_run(db, task_run.id, entry=queue_entry, worker_id=worker.id)
    if claim is None:
        return None
    await db.refresh(queue_entry)
    await db.refresh(task_run)
    return claim
