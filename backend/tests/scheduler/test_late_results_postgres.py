"""A late result and the sweep that interrupted it serialize on the same rows."""

import asyncio
from datetime import timedelta

from sqlalchemy import select

from app.models import AuditLog, TaskQueueEntry, TaskRun
from app.scheduler import TaskScheduler
from app.scheduler.execution.attempt_settlement import AttemptResult, Settlement
from app.scheduler.execution.task_run_kinds import _Outcome
from app.services.runtime_ownership.process_lease import renew_process_lease
from app.services.runtime_ownership.task_runs import settle_orphaned_task_runs
from tests.alembic_model_parity_support import requires_postgres
from tests.scheduler.scheduler_coordination_postgres_support import _scenario_test, _wait_blocked
from tests.scheduler.test_recovery_postgres import _claimed

pytestmark = requires_postgres


async def _race(maker, *, cancel):
    claim = await _claimed(maker)
    published = []

    async def follow_up(db, task, run, entry, outcome):
        published.append(run.id)

    async with maker() as db:
        task_id = (await db.get(TaskRun, claim.run_id)).task_id
        await renew_process_lease(db, ttl=timedelta(minutes=-1))
        await db.commit()

    def settlement():
        fields = {"status": "success", "error": None, "output": {"answer": 42}}
        return Settlement(TaskScheduler(session_factory=maker), task_id, claim, "any",
                          AttemptResult(fields, _Outcome()), follow_up)

    async with maker() as sweeper:
        assert len(await settle_orphaned_task_runs(sweeper)) == 1
        await sweeper.flush()
        late = [asyncio.create_task(settlement().settle()) for _ in range(2)]
        await _wait_blocked(maker)
        if cancel:
            (await sweeper.get(TaskRun, claim.run_id)).status = "cancelled"
            (await sweeper.get(TaskQueueEntry, claim.entry_id)).status = "cancelled"
        await sweeper.commit()
    closed = await asyncio.wait_for(asyncio.gather(*late), 20)
    async with maker() as db:
        run = await db.get(TaskRun, claim.run_id)
        logs = (await db.scalars(select(AuditLog).where(AuditLog.resource_id == claim.run_id))).all()
        if cancel:
            assert closed == [False, False] and published == []
            assert run.status == "cancelled" and run.output is None and len(logs) == 1
        else:
            assert sorted(closed) == [False, True] and published == [claim.run_id]
            assert run.status == "success" and run.output == {"answer": 42} and len(logs) == 2


async def _late_result_races(maker):
    await _race(maker, cancel=False)
    await _race(maker, cancel=True)


test_late_result_races = _scenario_test(_late_result_races)
