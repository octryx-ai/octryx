"""End chains whose process died: stop their device jobs, then let ``stopping`` settle as for any failed chain."""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy import and_, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ...database_time import database_now
from ...models import AgentChainRun, AuditLog, DeviceJob, Session
from ...models.runtime.process_lease import RuntimeProcessLease
from ..devices.agent_runtime import TASK_WAIT_SECONDS, stop_session_jobs

AUDIT_ACTION = "runtime.agent_chain_interrupted"
ERROR_OWNER_GONE = "agent_chain_interrupted: the process executing this chain stopped"
# Rows from before owners were recorded: a step waits at most TASK_WAIT_SECONDS for its turn, so a chain that started
# no step for longer than that, plus a margin, has no process left.
UNOWNED_SILENCE = timedelta(seconds=TASK_WAIT_SECONDS) + timedelta(minutes=30)


async def _candidates(db: AsyncSession) -> list[str]:
    now = await database_now(db)
    lease_gone = or_(RuntimeProcessLease.id.is_(None), RuntimeProcessLease.expires_at <= now)
    rows = await db.scalars(
        select(AgentChainRun.id)
        .outerjoin(RuntimeProcessLease, RuntimeProcessLease.id == AgentChainRun.owner_process_id)
        .where(AgentChainRun.status == "running", or_(
            and_(AgentChainRun.owner_process_id.is_not(None), lease_gone),
            and_(AgentChainRun.owner_process_id.is_(None), AgentChainRun.started_at <= now - UNOWNED_SILENCE),
        )).order_by(AgentChainRun.id)
    )
    return list(rows)


async def _locked(db: AsyncSession, run_id: str) -> AgentChainRun | None:
    # SQLite ignores FOR UPDATE: take its writer lock before reading the row again.
    if db.get_bind().dialect.name == "sqlite":
        await db.execute(update(AgentChainRun).where(AgentChainRun.id == run_id).values(status=AgentChainRun.status)
                         .execution_options(synchronize_session=False))
    return await db.get(AgentChainRun, run_id, populate_existing=True, with_for_update={"skip_locked": True})


async def _alive(db: AsyncSession, run: AgentChainRun) -> bool:
    if run.owner_process_id:
        expires = await db.scalar(select(RuntimeProcessLease.expires_at)
                                  .where(RuntimeProcessLease.id == run.owner_process_id).with_for_update(read=True))
        return expires is not None and expires > await database_now(db)
    steps = [row["session_id"] for row in run.step_results or [] if row.get("session_id")]
    latest = await db.scalar(select(Session.started_at).where(Session.id.in_(steps))
                             .order_by(Session.started_at.desc()).limit(1))
    return max(run.started_at, latest or run.started_at) > await database_now(db) - UNOWNED_SILENCE


async def _stop_steps(db: AsyncSession, run: AgentChainRun) -> int:
    # The stored rows are from before the batch was dispatched; only the jobs tell which steps really started.
    rows = [dict(row) for row in run.step_results or []]
    pending = {row["session_id"]: row for row in rows if row.get("status") == "pending" and row.get("session_id")}
    jobs = {job.session_id: job for job in await db.scalars(select(DeviceJob).where(
        DeviceJob.session_id.in_(pending), DeviceJob.owner_user_id == run.started_by,
    ).execution_options(populate_existing=True))}
    stopped = 0
    for session_id, row in pending.items():
        job = jobs.get(session_id)
        row["dispatched"] = job is not None
        if job is None:
            row["status"] = "not_started"
            continue
        failed = job.status not in DeviceJob.BUSY_STATUSES and job.status_reason
        row["status"] = "failed" if failed else "cancelled"  # settling turns a turn that was done into ``completed``
        stopped += await stop_session_jobs(db, session_id=session_id, actor_id=run.started_by)
    # Settling reads ``dispatched`` on every row; rows of older releases may lack it.
    run.step_results = [{"dispatched": False, **row} for row in rows]
    return stopped


async def interrupt_orphaned_chains(db: AsyncSession, *, trigger: str) -> list[AgentChainRun]:
    interrupted = []
    for run_id in await _candidates(db):
        run = await _locked(db, run_id)
        if run is None or run.status != "running" or await _alive(db, run):
            continue
        stopped = await _stop_steps(db, run)
        run.status, run.error = "stopping", ERROR_OWNER_GONE
        db.add(AuditLog(
            user_id=run.started_by, project_id=run.project_id, action=AUDIT_ACTION,
            resource_type="agent_chain_run", resource_id=run.id,
            details={"trigger": trigger, "owner_process_id": run.owner_process_id, "jobs_stopped": stopped},
        ))
        interrupted.append(run)
    await db.flush()
    return interrupted


__all__ = ["AUDIT_ACTION", "ERROR_OWNER_GONE", "UNOWNED_SILENCE", "interrupt_orphaned_chains"]
