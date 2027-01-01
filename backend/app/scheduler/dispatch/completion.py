"""Serialize an attempt's writes with reassignment, without locking during agent execution."""

from __future__ import annotations

from collections.abc import Callable
from contextlib import contextmanager

from sqlalchemy import event, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session

from ...models import TaskQueueEntry, TaskRun
from ...services.runtime_ownership.late_results import (
    lock_interrupted_attempt,
    record_late_result,
    replaced_since_interruption,
)
from ...services.worker_pool.state import release_worker_slot
from ...services.workflow_runs.finished_phases import hold_finished_phase
from ...time_utils import utc_now
from .claims import QueueClaim

_GUARDED_CLAIM = "guarded_queue_claim"  # AsyncSession.info: the attempt this session executes


class SupersededAttemptError(Exception):
    pass


def _lock_attempt(session: Session, claim: QueueClaim, task_id: str) -> None:
    # The conditional heartbeat also acquires SQLite's write lock. Always lock queue before run.
    matched = session.execute(
        update(TaskQueueEntry).where(
            TaskQueueEntry.id == claim.entry_id, TaskQueueEntry.task_run_id == claim.run_id,
            TaskQueueEntry.attempt_count == claim.generation, TaskQueueEntry.assigned_to == claim.worker_id,
            TaskQueueEntry.status == "in_progress", TaskQueueEntry.completed_at.is_(None),
        ).values(last_heartbeat=utc_now()).execution_options(synchronize_session=False)
    )
    if matched.rowcount != 1 or session.scalar(
        select(TaskRun.id).where(
            TaskRun.id == claim.run_id, TaskRun.task_id == task_id,
            TaskRun.status == "running", TaskRun.completed_at.is_(None),
        ).with_for_update()
    ) is None:
        raise SupersededAttemptError


@contextmanager
def guard_progress(db: AsyncSession, claim: QueueClaim | None, task_run: TaskRun):
    if claim is None:
        yield
        return

    def before_flush(session, context, instances):
        if task_run in session.dirty:
            _lock_attempt(session, claim, task_run.task_id)

    # Step logs and agent session links can be committed independently of the final result.
    event.listen(db.sync_session, "before_flush", before_flush)
    db.info[_GUARDED_CLAIM] = claim
    try:
        yield
    finally:
        db.info.pop(_GUARDED_CLAIM, None)
        event.remove(db.sync_session, "before_flush", before_flush)


async def lock_current_attempt(db: AsyncSession, task_run: TaskRun) -> bool:
    # Whether this session still executes the run. True keeps the attempt locked until the caller's commit, so a
    # reassignment waits; a direct run has no queue claim that could be reassigned.
    claim = db.info.get(_GUARDED_CLAIM)
    if claim is None:
        return True
    try:
        await db.run_sync(_lock_attempt, claim, task_run.task_id)
    except SupersededAttemptError:
        return False
    return True


def _close_pair(run: TaskRun, entry: TaskQueueEntry) -> None:
    run.completed_at = entry.completed_at = utc_now()
    entry.status = {"skipped": "skipped", "success": "completed"}.get(run.status, "failed")
    entry.last_error = run.error
    entry.result_session_id = run.session_id
    entry.assigned_to = None


async def finish_attempt(db: AsyncSession, claim: QueueClaim, task_run: TaskRun, domain: str) -> TaskQueueEntry:
    if task_run.id != claim.run_id:
        raise SupersededAttemptError
    with db.no_autoflush:
        await db.run_sync(_lock_attempt, claim, task_run.task_id)
        entry = await db.get(TaskQueueEntry, claim.entry_id, populate_existing=True)
    success = task_run.status == "success"
    _close_pair(task_run, entry)
    await db.flush()
    if claim.worker_id is not None:
        await release_worker_slot(db, claim.worker_id, priority=entry.priority, success=success,
                                  required_domain=domain, task_run=task_run)
    return entry


async def finish_interrupted_attempt(
    db: AsyncSession, claim: QueueClaim, apply: Callable[[TaskRun], None],
) -> bool | None:
    # None: nothing to reconcile. Otherwise whether the result may still be published.
    pair = await lock_interrupted_attempt(
        db, entry_id=claim.entry_id, run_id=claim.run_id, generation=claim.generation)
    if pair is None:
        return None
    run, entry = pair
    replaced = await replaced_since_interruption(db, run)
    interrupted_at = run.completed_at
    apply(run)
    # Failure handling would schedule a retry, and the sweep already decided against replaying this work.
    publish = run.status == "success" and not replaced
    _close_pair(run, entry)  # the sweep already returned the worker's slot
    record_late_result(db, run, entry, published=publish)
    if publish:
        await hold_finished_phase(db, run, interrupted_at=interrupted_at)
    return publish


async def defer_attempt(db: AsyncSession, claim: QueueClaim, task_id: str) -> bool:
    try:
        await db.run_sync(_lock_attempt, claim, task_id)
    except SupersededAttemptError:
        await db.rollback()
        return False
    entry = await db.get(TaskQueueEntry, claim.entry_id, populate_existing=True)
    run = await db.get(TaskRun, claim.run_id, populate_existing=True)
    entry.status = "pending"
    entry.assigned_to = entry.assigned_at = entry.started_at = entry.last_heartbeat = None
    run.status = "queued"
    run.owner_process_id = run.started_at = None
    if claim.worker_id is not None:
        await release_worker_slot(db, claim.worker_id, priority=entry.priority, success=False,
                                  required_domain="any", task_run=run)
    redis = entry.queue_backend == "redis"
    await db.commit()
    return redis
