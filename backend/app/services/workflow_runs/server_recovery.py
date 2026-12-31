"""Server turns whose process ended before they were sent: scheduled again, at most ``MAX_CLAIMS`` claims per pass."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import Session, WorkflowRun
from . import server_continuation as server
from .records import WorkflowRunError, lock_run, main_session_id
from .server_dispatch import MAX_CLAIMS, abandoned, may_dispatch, released
from .states import STATUS_RUNNING


async def recover_pending_turns(db: AsyncSession) -> list[str]:
    # Scheduling twice is safe: ``start_pending_turn`` claims the pending marker, so one turn starts.
    state = WorkflowRun.context[server.CONTEXT_KEY]["state"].as_string()
    runs = (await db.execute(select(WorkflowRun).where(
        WorkflowRun.status == STATUS_RUNNING, state.in_((server.STATE_PENDING, server.STATE_STARTED))))).scalars().all()
    recovered: list[str] = []
    for run in runs:
        if server._marker(run).get("state") == server.STATE_STARTED:
            if await _released_claim(db, run):
                recovered.append(run.id)
            continue
        thread = await _startable_thread(db, run)
        if thread is not None:
            server.schedule_continuation(thread.id)
            recovered.append(run.id)
    return recovered


async def _released_claim(db: AsyncSession, run: WorkflowRun) -> bool:
    seen = server._marker(run)
    if not await abandoned(db, seen) or await _startable_thread(db, run) is None:
        return False
    try:
        run = await lock_run(db, run)
    except WorkflowRunError:
        return False
    # Waiting for the claim may have refreshed the run: another sweep, a stop or a revoked right counts now.
    thread = await _startable_thread(db, run) if server._marker(run) == seen else None
    exhausted = int(seen.get("attempts") or 0) >= MAX_CLAIMS
    if thread is not None and exhausted:
        await server.pause_unsent(db, run, "interrupted")
    elif thread is not None:
        server._set_marker(run, released(seen, server.STATE_PENDING))
        server._after_commit(db, thread.id)
    await db.commit()
    return thread is not None and not exhausted


async def _startable_thread(db: AsyncSession, run: WorkflowRun) -> Session | None:
    from ..devices.job_state import BUSY_STATUSES
    from ..devices.jobs import thread_job

    if not server._current_pass(run, server._marker(run)):
        return None
    thread_id = await main_session_id(db, run)
    thread = await db.get(Session, thread_id) if thread_id else None
    if thread is None or thread.status == "running" or not await server._drives_itself(db, run, thread):
        return None
    job = await thread_job(db, thread.id)
    if job is not None and job.status in BUSY_STATUSES:
        return None  # the turn in progress ends first
    # Rights may have been revoked since the commit that asked for this turn.
    return thread if await may_dispatch(db, run, thread) else None


__all__ = ["recover_pending_turns"]
