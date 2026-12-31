"""Settle interrupted runs and their queue entries together, without replaying external work."""

from __future__ import annotations

import logging
from datetime import timedelta

from sqlalchemy import and_, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from ...database_time import database_now
from ...models import AuditLog, Task, TaskQueueEntry, TaskRun, WorkerRuntimeState
from ...models.runtime.process_lease import RuntimeProcessLease
from ...models.worker.capacity import return_slot

logger = logging.getLogger(__name__)

ERROR_OWNER_GONE = "Interrupted: the process executing this run stopped"
STARTUP_ERROR = "Marked stale after scheduler startup"
INTERRUPTION_ERRORS = (ERROR_OWNER_GONE, STARTUP_ERROR)
HEARTBEAT_GRACE = timedelta(minutes=30)
TERMINAL_QUEUE = {"success": "completed", "completed": "completed", "skipped": "skipped",
                  "cancelled": "cancelled", "canceled": "cancelled", "error": "failed", "failed": "failed"}


async def _candidates(db: AsyncSession, startup: bool):
    now = await database_now(db)
    active = TaskQueueEntry.status.in_(("pending", "in_progress"))
    missing = TaskQueueEntry.id.is_(None)
    unowned = or_(TaskQueueEntry.last_heartbeat.is_(None), TaskQueueEntry.last_heartbeat <= now - HEARTBEAT_GRACE)
    unavailable = or_(RuntimeProcessLease.id.is_(None), RuntimeProcessLease.expires_at <= now)
    running = and_(TaskRun.status == "running", unavailable, or_(
        TaskRun.owner_process_id.is_not(None),
        and_(TaskQueueEntry.id.is_not(None), unowned),
        missing if startup else False,
    ))
    inconsistent = or_(
        and_(active, TaskRun.status.in_(tuple(TERMINAL_QUEUE))),
        and_(TaskRun.status == "queued", or_(
            missing, TaskQueueEntry.status != "pending", TaskQueueEntry.started_at.is_not(None),
            TaskQueueEntry.completed_at.is_not(None), TaskQueueEntry.assigned_to.is_not(None),
        )),
    )
    return (await db.execute(
        select(TaskRun.id, TaskQueueEntry.id).outerjoin(TaskQueueEntry, TaskQueueEntry.task_run_id == TaskRun.id)
        .outerjoin(RuntimeProcessLease, RuntimeProcessLease.id == TaskRun.owner_process_id)
        .where(or_(running, inconsistent)).order_by(TaskRun.id)
    )).all()


async def _locked(db: AsyncSession, model, key):
    # SQLite ignores FOR UPDATE. Acquire the writer lock before refreshing either half of the pair.
    if db.get_bind().dialect.name == "sqlite":
        await db.execute(update(model).where(model.id == key).values(status=model.status)
                         .execution_options(synchronize_session=False))
    return await db.get(model, key, populate_existing=True, with_for_update={"skip_locked": True})


async def _protected(db: AsyncSession, run: TaskRun, entry: TaskQueueEntry | None, startup: bool) -> bool:
    if run.owner_process_id:
        expiry = await db.scalar(select(RuntimeProcessLease.expires_at)
                                 .where(RuntimeProcessLease.id == run.owner_process_id).with_for_update(read=True))
        return expiry is not None and expiry > await database_now(db)
    if entry is None:
        return not startup
    return entry.last_heartbeat is not None and entry.last_heartbeat > await database_now(db) - HEARTBEAT_GRACE


async def _audit(db, run, entry, startup, action):
    project_id = entry.project_id if entry else None
    if not project_id:
        project_id = await db.scalar(select(Task.project_id).where(Task.id == run.task_id))
    heartbeat = entry.last_heartbeat if entry else None
    db.add(AuditLog(
        user_id=run.started_by, project_id=project_id,
        resource_type="task_run", resource_id=run.id, action="runtime.task_recovery",
        details={"trigger": "startup" if startup else "sweep", "decision": action,
                 "run_status": run.status, "owner_process_id": run.owner_process_id,
                 "entry_id": entry.id if entry else None, "queue_status": entry.status if entry else None,
                 "worker_id": entry.assigned_to if entry else None,
                 "generation": entry.attempt_count if entry else None,
                 "last_heartbeat": heartbeat.isoformat() if heartbeat else None},
    ))


async def _settle_pair(db, run_id, entry_id, startup):
    entry = await _locked(db, TaskQueueEntry, entry_id) if entry_id else None
    if entry_id and (not entry or entry.task_run_id != run_id):
        return None
    run = await _locked(db, TaskRun, run_id)
    if run is None:
        return None
    if not entry and await db.scalar(select(TaskQueueEntry.id).where(TaskQueueEntry.task_run_id == run_id)):
        return None
    active = entry is not None and entry.status in {"pending", "in_progress"}
    if run.status == "running":
        if await _protected(db, run, entry, startup):
            return None
    elif run.status == "queued":
        if entry and entry.status == "pending" and not (entry.assigned_to or entry.started_at or entry.completed_at):
            return None
    elif not active or run.status not in TERMINAL_QUEUE:
        return None

    runtime = None
    if active and entry.assigned_to and entry.status == "in_progress":
        runtime = await db.get(WorkerRuntimeState, entry.assigned_to, with_for_update={"skip_locked": True},
                               populate_existing=True)
        if runtime is None and await db.scalar(
            select(WorkerRuntimeState.worker_id).where(WorkerRuntimeState.worker_id == entry.assigned_to)
        ):
            return None  # another transaction is accounting for this worker
    unstarted = (run.status == "queued" and active and not run.completed_at and not run.session_id
                 and not entry.completed_at and not entry.started_at and not entry.attempt_count)
    interrupted = run.status == "running" or (run.status == "queued" and not unstarted)
    async with db.begin_nested():
        await _audit(db, run, entry, startup, "interrupt" if interrupted else "reconcile")
        if interrupted:
            run.status = "error"
            run.error = STARTUP_ERROR if startup else ERROR_OWNER_GONE
            run.completed_at = await database_now(db)
        if runtime is not None:
            return_slot(runtime)
        if active:
            await _settle_entry(db, run, entry)
    return run if interrupted else None


async def _settle_entry(db, run, entry):
    entry.assigned_to = None
    if run.status == "queued":
        entry.status = "pending"
        entry.assigned_at = entry.started_at = entry.last_heartbeat = None
        return
    entry.status = TERMINAL_QUEUE[run.status]
    entry.completed_at = run.completed_at or await database_now(db)
    entry.result_session_id = run.session_id
    entry.last_error = run.error


async def settle_orphaned_task_runs(db: AsyncSession, *, startup: bool = False) -> list[TaskRun]:
    interrupted = []
    for run_id, entry_id in await _candidates(db, startup):
        try:
            run = await _settle_pair(db, run_id, entry_id, startup)
        except IntegrityError:
            if not db.is_active:
                raise
            logger.error("Task recovery integrity error for run %s, entry %s", run_id, entry_id)
            continue
        if run is not None:
            interrupted.append(run)
    return interrupted
