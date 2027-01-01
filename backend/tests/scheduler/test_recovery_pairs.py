"""Task runs and queue assignments recover together across independent sessions."""

import asyncio
from datetime import timedelta

import pytest
from sqlalchemy import select

from app.models import AuditLog, TaskRun
from app.scheduler import TaskScheduler
from app.scheduler.dispatch.claims import claim_run, claim_worker_assignment
from app.services.restart_recovery.interrupted_turns import settle_interrupted_turns
from app.services.runtime_ownership.process_lease import renew_process_lease
from app.services.runtime_ownership.settlement import TRIGGER_SWEEP
from app.services.runtime_ownership.task_runs import settle_orphaned_task_runs
from app.time_utils import utc_now
from tests.scheduler.test_claim_generation import _setup

pytestmark = [pytest.mark.asyncio, pytest.mark.committed_db]


async def _recover(db, startup):
    scheduler = TaskScheduler()
    if startup:
        await scheduler._mark_stale_running_runs(db)
    else:
        await settle_interrupted_turns(db, trigger=TRIGGER_SWEEP)
    await db.commit()


@pytest.mark.parametrize("startup", [True, False])
@pytest.mark.parametrize("live", [True, False])
@pytest.mark.parametrize("local", [True, False])
async def test_owner_lease_decides_even_without_queue_heartbeat(db, auth_user, startup, live, local):
    _, _, entry, worker = await _setup(db, auth_user)
    run = await db.get(TaskRun, entry.task_run_id)
    if live:
        await renew_process_lease(db)
    if local:
        await claim_run(db, run.id)
        await db.refresh(entry)
    else:
        await claim_worker_assignment(db, worker=worker, queue_entry=entry, task_run=run)
    entry.last_heartbeat = None
    await db.commit()
    await _recover(db, startup)
    await db.refresh(entry)
    await db.refresh(run)
    await db.refresh(worker.runtime_state)
    assert (run.status, entry.status) == (("running", "in_progress") if live else ("error", "failed"))
    assert worker.runtime_state.active_tasks_count == int(live and not local)
    if not live:
        assert entry.completed_at == run.completed_at and entry.completed_at is not None
        assert entry.assigned_to is None and entry.attempt_count == 1


async def test_competing_sweeps_preserve_other_slot_and_audit_once(db, auth_user):
    factory, _, entry, worker = await _setup(db, auth_user)
    run = await db.get(TaskRun, entry.task_run_id)
    worker.runtime_state.active_tasks_count = 1
    worker.runtime_state.available_slots = 2
    await claim_worker_assignment(db, worker=worker, queue_entry=entry, task_run=run)
    old = utc_now() - timedelta(hours=2)
    entry.last_heartbeat = old
    await db.commit()
    barrier = asyncio.Barrier(2)

    async def sweep():
        async with factory() as session:
            await barrier.wait()
            runs = await settle_orphaned_task_runs(session)
            await session.commit()
            return len(runs)

    assert sorted(await asyncio.wait_for(asyncio.gather(sweep(), sweep()), 20)) == [0, 1]
    await db.refresh(worker.runtime_state)
    assert (worker.runtime_state.active_tasks_count, worker.runtime_state.available_slots) == (1, 2)
    records = (await db.scalars(select(AuditLog).where(AuditLog.resource_id == run.id))).all()
    assert len(records) == 1
    assert records[0].details["worker_id"] == worker.id
    assert records[0].details["last_heartbeat"] == old.isoformat()


@pytest.mark.parametrize("run_status", ["success", "cancelled", "error"])
async def test_terminal_run_cannot_be_requeued(db, auth_user, run_status):
    _, _, entry, worker = await _setup(db, auth_user)
    run = await db.get(TaskRun, entry.task_run_id)
    await claim_worker_assignment(db, worker=worker, queue_entry=entry, task_run=run)
    run.status = run_status
    run.completed_at = utc_now()
    run.output = {"preserved": True}
    await db.commit()
    await _recover(db, False)
    await db.refresh(entry)
    await db.refresh(run)
    assert entry.status == {"success": "completed", "error": "failed", "cancelled": "cancelled"}[run_status]
    assert run.status == run_status and run.output == {"preserved": True}
    await db.refresh(worker.runtime_state)
    assert worker.runtime_state.active_tasks_count == 0


@pytest.mark.parametrize("state", ["missing", "completed", "in_progress"])
async def test_unpaired_queued_run_is_isolated_unless_provably_unstarted(db, auth_user, state):
    _, _, entry, _ = await _setup(db, auth_user)
    run = await db.get(TaskRun, entry.task_run_id)
    if state == "missing":
        await db.delete(entry)
    else:
        entry.status = state
    await db.commit()
    await _recover(db, False)
    await db.refresh(run)
    if state == "in_progress":
        await db.refresh(entry)
        assert run.status == "queued" and entry.status == "pending" and entry.attempt_count == 0
    else:
        assert run.status == "error" and run.completed_at is not None


async def test_recovery_does_not_replay_started_work_without_an_owner(db, auth_user):
    _, _, entry, _ = await _setup(db, auth_user)
    run = await db.get(TaskRun, entry.task_run_id)
    entry.status = "in_progress"
    entry.attempt_count = 1
    entry.started_at = utc_now() - timedelta(hours=1)
    await db.commit()
    await _recover(db, False)
    await db.refresh(run)
    await db.refresh(entry)
    assert (entry.status, run.status, entry.attempt_count) == ("failed", "error", 1)
