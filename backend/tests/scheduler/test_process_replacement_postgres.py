"""Process replacement on real PostgreSQL: one successor, one run per fire, and no recovery of a turn another
process has just taken over. Needs ``OCTRYX_TEST_LEDGER_POSTGRES_URL``, a disposable database migrated to head."""

from __future__ import annotations

import asyncio
import uuid
from datetime import timedelta

import pytest
from sqlalchemy import delete, update

from app.models import ContextCheckpoint, SchedulerOwnerLease, Session, Task, TaskQueueEntry
from app.models.runtime.process_lease import RuntimeProcessLease
from app.scheduler import TaskScheduler
from app.scheduler.coordination.owner_lease import acquire_owner_lease, admit_owner, renew_owner_lease
from app.services.worker_pool.state import get_or_create_worker_pool_config
from app.time_utils import utc_now
from tests.knowledge_evidence_seed_support import seed_member, seed_workspace
from tests.knowledge_retention_postgres_support import (
    UNGRANTED_ROW_WAIT,
    postgres_sessions,
    requires_postgres,
    until,
)
from tests.scheduler.scheduler_coordination_postgres_support import _runs, _seed

pytestmark = [pytest.mark.asyncio, requires_postgres]
WAIT_SECONDS = 20


@pytest.fixture
async def sessions():
    engine, factory = postgres_sessions()

    async def clear_owner():
        async with factory() as db:
            await db.execute(delete(SchedulerOwnerLease))
            await db.commit()

    try:
        await clear_owner()
        yield factory
        await clear_owner()
    finally:
        await engine.dispose()


async def _expire_owner(factory) -> None:
    async with factory() as db:
        await db.execute(update(SchedulerOwnerLease).values(expires_at=utc_now() - timedelta(minutes=5)))
        await db.commit()


async def test_two_successors_of_a_dead_owner_yield_one_epoch(sessions):
    async with sessions() as db:
        assert await acquire_owner_lease(db, process_id="old") == 1
        await db.commit()
    await _expire_owner(sessions)

    async with sessions() as first, sessions() as second, sessions() as observer:
        assert await acquire_owner_lease(first, process_id="first") == 2
        waiting = asyncio.create_task(acquire_owner_lease(second, process_id="second"))
        await until(observer, UNGRANTED_ROW_WAIT, 1)
        assert not waiting.done()
        await first.commit()
        assert await asyncio.wait_for(waiting, WAIT_SECONDS) is None
        await second.commit()

    async with sessions() as db:
        assert not await renew_owner_lease(db, process_id="old", epoch=1)
        assert not await admit_owner(db, process_id="old", epoch=1)
        assert await acquire_owner_lease(db, process_id="old") is None, "a restarted owner stays standby"
        assert await admit_owner(db, process_id="first", epoch=2)
        await db.rollback()


async def test_a_replaced_owner_adds_no_run_and_the_queued_one_is_claimed_once(sessions):
    task_id, scheduler_id, fingerprint = await _seed(sessions)
    async with sessions() as db:
        await get_or_create_worker_pool_config(db, (await db.get(Task, task_id)).project_id)
        await db.commit()
    old, new = TaskScheduler(session_factory=sessions), TaskScheduler(session_factory=sessions)
    fire = ("scheduler", fingerprint, task_id, "scheduler", scheduler_id)
    for scheduler in (old, new):
        scheduler.scheduler.start(paused=True)
    try:
        await old._coordinator.tick()
        await _expire_owner(sessions)
        await new._coordinator.tick()
        assert (old._coordinator.epoch, new._coordinator.epoch) == (1, 2)

        fired = await asyncio.wait_for(
            asyncio.gather(old._coordinator.fire(*fire), new._coordinator.fire(*fire)), WAIT_SECONDS)
        assert fired[0] is None and fired[1] is not None
        assert await _runs(sessions, task_id) == 1
        assert not old._coordinator.is_owner

        # The run was only queued when its process went away: its replacements start it once.
        run_id = fired[1]["task_run_id"]
        restarted = [TaskScheduler(session_factory=sessions) for _ in range(2)]
        claims = await asyncio.wait_for(
            asyncio.gather(*(scheduler.claim_queued_run(run_id) for scheduler in restarted)), WAIT_SECONDS)
        assert claims.count(None) == 1
        assert await TaskScheduler(session_factory=sessions).claim_queued_run(run_id) is None
        async with sessions() as db:
            entry = await db.get(TaskQueueEntry, fired[1]["queue_entry_id"])
            assert (entry.status, entry.attempt_count) == ("in_progress", 1)
    finally:
        for scheduler in (old, new):
            scheduler.scheduler.shutdown(wait=False)


async def test_startup_recovery_leaves_a_turn_taken_over_while_it_runs(sessions):
    now, live, gone = utc_now(), str(uuid.uuid4()), str(uuid.uuid4())
    async with sessions() as db:
        user_id = await seed_member(db, workspace_id=await seed_workspace(db))
        db.add(RuntimeProcessLease(id=live, started_at=now, heartbeat_at=now, expires_at=now + timedelta(hours=1)))
        rows = [Session(id=str(uuid.uuid4()), user_id=user_id, agent_type="change", status="active", metadata_={},
                        run_status="in_progress", recovery_policy="auto_retry", turn_owner_process_id=gone)
                for _ in range(2)]
        db.add_all(rows)
        await db.flush()
        db.add_all([ContextCheckpoint(id=str(uuid.uuid4()), session_id=row.id, checkpoint_name="turn",
                                      status="active") for row in rows])
        await db.commit()
        taken_id, abandoned_id = (row.id for row in rows)

    async def recover():
        async with sessions() as db:
            await TaskScheduler(session_factory=sessions)._recover_interrupted_runs(db)

    async with sessions() as rival, sessions() as observer:
        await rival.execute(update(Session).where(Session.id == taken_id).values(turn_owner_process_id=live))
        recovery = asyncio.create_task(recover())
        await until(observer, UNGRANTED_ROW_WAIT, 1)
        await rival.commit()
        await asyncio.wait_for(recovery, WAIT_SECONDS)

    async with sessions() as db:
        taken, abandoned = await db.get(Session, taken_id), await db.get(Session, abandoned_id)
        assert (taken.run_status, taken.turn_owner_process_id) == ("in_progress", live)
        assert abandoned.run_status is None
