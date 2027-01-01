"""A multi-step Action swept during a step keeps what its steps did and starts no further step."""

import pytest
from sqlalchemy import select

from app.models import Session, TaskQueueEntry, TaskRun
from app.models.project.task import TaskStep
from app.scheduler.execution import task_execution as execution
from tests.scheduler.late_result_support import swept_by_another_process
from tests.scheduler.test_claim_settlement import attempt  # noqa: F401 - fixture

pytestmark = [pytest.mark.asyncio, pytest.mark.committed_db]
RUN_TASK = execution._run_task


@pytest.fixture
async def steps(attempt, monkeypatch):  # noqa: F811
    async with attempt.factory() as db:
        for position in (1, 2, 3):
            db.add(TaskStep(task_id=attempt.task.id, position=position, name=f"step {position}",
                            step_type="analysis", instructions="work", is_enabled=True))
        await db.commit()
    ran, during = [], {}

    async def run_agent(db, task, prompt, *, session_metadata, **kwargs):
        position = int(session_metadata["step_name"].split()[-1])
        ran.append(position)
        session = Session(user_id=task.owner_id, project_id=task.project_id, agent_type="change", status="active")
        db.add(session)
        await db.commit()
        if position in during:
            await during[position]()
        return session, {"response": f"result {position}"}

    monkeypatch.setattr(attempt.scheduler, "_run_agent_for_task", run_agent)
    monkeypatch.setattr(execution, "_run_task", RUN_TASK)
    return ran, during


@pytest.mark.parametrize("startup", [False, True])
async def test_sweep_during_a_step_keeps_it_and_starts_no_other(attempt, steps, startup):  # noqa: F811
    ran, during = steps
    during[2] = lambda: swept_by_another_process(attempt, startup=startup)
    await attempt.execute()
    assert ran == [1, 2]
    assert await attempt.state() == ("error", "failed", 0)
    assert [row["position"] for row in attempt.run.steps_log] == [1, 2]
    assert attempt.run.output["interrupted_step"] == {"position": 2, "output": {"response": "result 2"}}
    assert len(attempt.run.output["session_ids"]) == 2
    assert "step 2" in attempt.run.error and attempt.entry.last_error == attempt.run.error
    for effect in attempt.effects.values():
        effect.assert_not_awaited()
    await attempt.execute()
    assert ran == [1, 2]
    async with attempt.factory() as db:
        assert len((await db.scalars(select(TaskRun).where(TaskRun.task_id == attempt.task.id))).all()) == 1


async def test_sweep_during_the_last_step_completes_the_run(attempt, steps):  # noqa: F811
    ran, during = steps
    during[3] = lambda: swept_by_another_process(attempt)
    await attempt.execute()
    assert ran == [1, 2, 3]
    assert await attempt.state() == ("success", "completed", 0)
    assert attempt.run.error is None and len(attempt.run.steps_log) == 3
    assert attempt.run.output["step_statuses"] == ["success"] * 3
    attempt.effects["_deliver_output"].assert_awaited_once()


@pytest.mark.parametrize("change", ["cancelled", "generation"])
async def test_newer_decision_during_a_step_wins(attempt, steps, change):  # noqa: F811
    ran, during = steps

    async def replace():
        await swept_by_another_process(attempt)
        async with attempt.factory() as other:
            entry = await other.get(TaskQueueEntry, attempt.entry.id)
            if change == "cancelled":
                (await other.get(TaskRun, attempt.run.id)).status = entry.status = "cancelled"
            else:
                entry.attempt_count += 1
            await other.commit()

    during[2] = replace
    await attempt.execute()
    assert ran == [1, 2]
    assert (await attempt.state())[0] == ("cancelled" if change == "cancelled" else "error")
    assert attempt.run.output is None and len(attempt.run.steps_log) == 1
