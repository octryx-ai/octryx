"""Row-lock races between lease renewal, recovery and successful completion."""

import asyncio
from datetime import timedelta

from sqlalchemy import select

from app.models import AuditLog, Task, TaskQueueEntry, TaskRun
from app.models.runtime.process_lease import RuntimeProcessLease
from app.scheduler.dispatch.claims import claim_run
from app.scheduler.dispatch.completion import finish_attempt
from app.services.runtime_ownership.process_lease import renew_process_lease
from app.services.runtime_ownership.task_runs import settle_orphaned_task_runs
from tests.alembic_model_parity_support import requires_postgres
from tests.scheduler.scheduler_coordination_postgres_support import _scenario_test, _seed, _wait_blocked

pytestmark = requires_postgres


async def _claimed(maker):
    task_id, _, _ = await _seed(maker)
    async with maker() as db:
        task = await db.get(Task, task_id)
        run = TaskRun(task_id=task.id, status="queued", started_by=task.owner_id)
        db.add(run)
        await db.flush()
        db.add(TaskQueueEntry(task_run_id=run.id, project_id=task.project_id))
        await db.flush()
        claim = await claim_run(db, run.id)
        await db.commit()
        return claim


async def _sweep(maker):
    async with maker() as db:
        interrupted = await settle_orphaned_task_runs(db)
        await db.commit()
        return len(interrupted)


async def _recovery_races(maker):
    claim = await _claimed(maker)
    async with maker() as db:
        owner = await renew_process_lease(db, ttl=timedelta(minutes=-1))
        await db.commit()
        await renew_process_lease(db)
        sweep = asyncio.create_task(_sweep(maker))
        await _wait_blocked(maker)
        await db.commit()
        assert await asyncio.wait_for(sweep, 10) == 0
        run = await db.get(TaskRun, claim.run_id)
        assert run.status == "running"
        lease = await db.get(RuntimeProcessLease, owner)
        await db.delete(lease)
        await db.commit()
        run.status = "success"
        await finish_attempt(db, claim, run, "any")
        assert await asyncio.wait_for(_sweep(maker), 10) == 0
        await db.commit()
        assert await _sweep(maker) == 0

    other = await _claimed(maker)
    results = await asyncio.wait_for(asyncio.gather(_sweep(maker), _sweep(maker)), 15)
    assert sorted(results) == [0, 1]
    async with maker() as db:
        assert (await db.get(TaskQueueEntry, claim.entry_id)).status == "completed"
        assert (await db.get(TaskQueueEntry, other.entry_id)).status == "failed"
        logs = (await db.scalars(select(AuditLog).where(AuditLog.resource_id == other.run_id))).all()
        assert len(logs) == 1


test_recovery_races = _scenario_test(_recovery_races)
