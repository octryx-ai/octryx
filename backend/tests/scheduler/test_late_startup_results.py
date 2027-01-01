"""A result that outlived its lease also survives the sweep a starting scheduler runs."""

import pytest

from app.models import Session, TaskRun
from app.scheduler.dispatch import registration
from app.scheduler.execution import task_execution as execution
from app.services.runtime_ownership.task_runs import STARTUP_ERROR, settle_orphaned_task_runs
from tests.scheduler.late_result_support import swept_by_another_process
from tests.scheduler.test_claim_settlement import attempt  # noqa: F401 - fixture

pytestmark = [pytest.mark.asyncio, pytest.mark.committed_db]


@pytest.mark.parametrize("cancelled", [False, True])
async def test_startup_sweep_keeps_the_late_result(attempt, monkeypatch, cancelled):  # noqa: F811
    async def work(session, scheduler, task, task_run, *args, **kwargs):
        await swept_by_another_process(attempt, startup=True)
        async with attempt.factory() as other:
            run = await other.get(TaskRun, attempt.run.id)
            assert run.error == STARTUP_ERROR
            if cancelled:
                run.status = "cancelled"
                await other.commit()
        task_run.status, task_run.output = "success", {"answer": 42}

    monkeypatch.setattr(execution, "_run_task", work)
    await attempt.execute()
    status, _, slots = await attempt.state()
    assert (status, slots) == ("cancelled" if cancelled else "success", 0)
    assert attempt.run.output == (None if cancelled else {"answer": 42})
    assert attempt.effects["_deliver_output"].await_count == int(not cancelled)


@pytest.mark.parametrize("accepted", [False, True])
async def test_startup_only_closes_sessions_of_runs_still_interrupted(attempt, monkeypatch, accepted):  # noqa: F811
    async with attempt.factory() as db:
        session = Session(user_id=attempt.task.owner_id, project_id=attempt.task.project_id, agent_type="change",
                          status="active")
        db.add(session)
        await db.flush()
        (await db.get(TaskRun, attempt.run.id)).session_id = session.id
        await db.commit()

    async def settled(db, **kwargs):
        runs = await settle_orphaned_task_runs(db, **kwargs)
        await db.commit()
        if accepted:
            async with attempt.factory() as other:
                run = await other.get(TaskRun, attempt.run.id)
                run.status, run.error = "success", None
                await other.commit()
        return runs

    monkeypatch.setattr(registration, "settle_orphaned_task_runs", settled)
    await swept_by_another_process(attempt, startup=True)
    async with attempt.factory() as db:
        assert (await db.get(Session, session.id)).status == ("active" if accepted else "error")
