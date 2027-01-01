"""Cancel an active run and its current assignment in the caller's transaction."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...db.core import ensure_savepoint_transaction
from ...models import TaskQueueEntry, TaskRun, WorkerRuntimeState
from ...models.worker.capacity import return_slot
from ...time_utils import utc_now


async def cancel_active_run(db: AsyncSession, run: TaskRun, *, session_id: str | None = None) -> bool:
    await ensure_savepoint_transaction(db)
    entry = await db.scalar(
        select(TaskQueueEntry).where(TaskQueueEntry.task_run_id == run.id)
        .with_for_update().execution_options(populate_existing=True)
    )
    await db.refresh(run, with_for_update=True)
    if run.completed_at is not None or run.status not in {"queued", "pending", "running", "in_progress"}:
        return False
    if session_id and run.session_id and session_id != run.session_id:
        return False
    run.status = "cancelled"
    run.completed_at = utc_now()
    if entry is not None and entry.completed_at is None:
        if entry.status == "in_progress" and entry.assigned_to:
            runtime = await db.get(WorkerRuntimeState, entry.assigned_to, with_for_update=True, populate_existing=True)
            if runtime is not None:
                return_slot(runtime)
        entry.assigned_to = None
        entry.status = "cancelled"
        entry.completed_at = run.completed_at
    return True
