"""A phase whose turn finished late is never run again by continuing the workflow run its sweep paused."""

import uuid
from datetime import timedelta

import pytest
from sqlalchemy import select

from app.models import Session, TaskRun, User, WorkflowRun, WorkflowRunEvent, WorkflowRunSession
from app.scheduler.execution import task_execution as execution
from app.services.runtime_ownership.process_identity import current_process_id
from app.services.workflow_runs import engine
from app.services.workflow_runs.pause import continue_run
from app.services.workflow_runs.records import WorkflowRunError
from app.time_utils import utc_now
from tests.scheduler.late_result_support import swept_by_another_process
from tests.scheduler.test_claim_settlement import attempt  # noqa: F401 - fixture

pytestmark = [pytest.mark.asyncio, pytest.mark.committed_db]


@pytest.fixture
async def phase(attempt, monkeypatch):  # noqa: F811
    async with attempt.factory() as db:
        session = Session(user_id=attempt.task.owner_id, project_id=attempt.task.project_id, agent_type="change",
                          status="running", metadata_={}, turn_owner_process_id=current_process_id())
        workflow = WorkflowRun(project_id=attempt.task.project_id, workflow_kind="phased", workflow_key="delivery",
                               requested_by=attempt.task.owner_id, status="running", current_node_id="implement",
                               node_state={"node_id": "implement", "entry": 2})
        db.add_all([session, workflow])
        await db.flush()
        db.add(WorkflowRunSession(run_id=workflow.id, session_id=session.id, role="main", runtime="chat", active=True))
        (await db.get(TaskRun, attempt.run.id)).session_id = session.id
        await db.commit()
    outcome = {"status": "success", "then": None}

    async def work(db, scheduler, task, task_run, *args, **kwargs):
        await swept_by_another_process(attempt)
        if outcome["then"]:
            async with attempt.factory() as other:
                await outcome["then"](other, await other.get(WorkflowRun, workflow.id))
                await other.commit()
        task_run.status, task_run.output = outcome["status"], {"response": "done"}

    monkeypatch.setattr(execution, "_run_task", work)

    async def stored():
        async with attempt.factory() as db:
            return await db.get(WorkflowRun, workflow.id)

    return outcome, stored


async def test_continue_does_not_repeat_a_phase_that_finished_late(attempt, phase, monkeypatch):  # noqa: F811
    _, stored = phase
    restarted = []

    async def restart(*args, **kwargs):
        restarted.append(args)

    monkeypatch.setattr(engine, "restart_at", restart)
    await attempt.execute()
    assert (await attempt.state())[0] == "success"
    run = await stored()
    pause = run.node_state["pause"]
    assert (run.status, run.pause_reason, run.current_node_id) == ("paused", "needs_input", "implement")
    assert pause["task_run_id"] == attempt.run.id and "finished" in pause["message"]
    async with attempt.factory() as db:
        with pytest.raises(WorkflowRunError, match="change the plan or abort"):
            await continue_run(db, await db.get(WorkflowRun, run.id), k=1, is_admin=False,
                               user=await db.get(User, run.requested_by))
        events = (await db.scalars(select(WorkflowRunEvent.detail).where(
            WorkflowRunEvent.run_id == run.id, WorkflowRunEvent.kind == "paused"))).all()
    assert restarted == [] and len(events) == 2


async def test_failed_turn_keeps_the_restart(attempt, phase):  # noqa: F811
    outcome, stored = phase
    outcome["status"] = "error"
    await attempt.execute()
    assert (await stored()).node_state["pause"]["resume"]["kind"] == "restart"


@pytest.mark.parametrize("change", ["continued", "stopped", "newer_pass"])
async def test_a_run_that_moved_on_is_left_alone(attempt, phase, change):  # noqa: F811
    outcome, stored = phase

    async def move(db, run):
        if change == "newer_pass":
            db.add(WorkflowRunEvent(id=str(uuid.uuid4()), run_id=run.id, kind="node_entered", node_id="implement",
                                    created_at=utc_now() + timedelta(seconds=1)))
        else:
            run.status, run.pause_reason = ("running", None) if change == "continued" else ("stopped", None)
        run.state_version = int(run.state_version or 0) + 1

    outcome["then"] = move
    await attempt.execute()
    assert (await attempt.state())[0] == "success"
    run = await stored()
    assert run.status == {"continued": "running", "stopped": "stopped", "newer_pass": "paused"}[change]
    assert run.node_state["pause"]["code"] == "interrupted_by_restart"
