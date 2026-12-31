"""An alert's workflow turn stays bound to its delivery across a scheduler retry, and a refusal names its real cause."""

from __future__ import annotations

import pytest
from sqlalchemy import select

from app.models import FailedTaskRun, Session, TaskRun, User, WorkflowRun
from app.models.integration.webhook import Webhook, WebhookEvent
from app.runtime_lifecycle import get_task_scheduler
from app.services.admin.connector import admin_webhook_service
from app.services.secure_work.intake.registry import sync_task_types
from app.services.workflow_runs import automation
from app.services.workflow_runs.graph import graph_for_run
from app.services.workflow_runs.octryx.continuation_marker import _device_target
from app.services.workflow_runs.octryx.run_turn import _continuation_refusal, start_run_turn
from app.services.workflow_runs.records import active_run_for_session
from tests.scripted_pool_support import scripted_pool  # noqa: F401 - fixture
from tests.test_inbound_alert_starts_action import _setup

pytestmark = pytest.mark.usefixtures("scripted_pool")


async def _deliver(db):
    admin, _project, task, created = await _setup(db)
    task.config = {**task.config, "workflow_run": {"workflow_key": "incident-analysis",
                                                   "repository": "github:acme/pay", "jira_project_key": "OPS"}}
    await db.commit()
    accepted = await admin_webhook_service.send_test_alert(
        db, webhook_id=created["id"], viewer_id=admin.id, sample="firing_error_rate",
        intake_task_types=sync_task_types)
    return admin, task, created["id"], accepted


async def _execute(task_id: str, attempt_id: str, trigger_type: str, trigger_id: str) -> None:
    await get_task_scheduler()._execute_task(task_id, task_run_id=attempt_id, trigger_type=trigger_type,
                                             trigger_id=trigger_id)


async def _turn_state(db, attempt_id: str):
    attempt = await db.get(TaskRun, attempt_id, populate_existing=True)
    run = await active_run_for_session(db, attempt.session_id)
    assert run is not None, (attempt.status, attempt.error)
    session = await db.get(Session, attempt.session_id)
    node = (await graph_for_run(db, run)).nodes[run.current_node_id]
    return attempt, run, session, node, _device_target(session)


@pytest.fixture
async def retried(client, db, monkeypatch):
    scheduler, retries = get_task_scheduler(), []
    monkeypatch.setattr(scheduler, "_schedule_failed_task_retry", lambda **kwargs: retries.append(kwargs))
    admin, task, hook_id, accepted = await _deliver(db)
    real_start = automation.start_action_run

    async def unavailable(*_args, **_kwargs):
        raise RuntimeError("runner temporarily unavailable")

    monkeypatch.setattr(automation, "start_action_run", unavailable)
    await _execute(task.id, accepted["task_run_id"], "webhook", hook_id)
    assert len(retries) == 1 and (await db.execute(select(WorkflowRun.id))).first() is None
    monkeypatch.setattr(automation, "start_action_run", real_start)
    # What the scheduler's retry job does when it is due.
    retry = retries[0]
    queued = await scheduler.run_task_now(task.id, trigger_type="retry", trigger_id=retry["failed_task_run_id"],
                                          started_by=retry["started_by"], run_input=retry["run_input"])
    await _execute(task.id, queued["task_run_id"], "retry", retry["failed_task_run_id"])
    return admin, accepted, queued["task_run_id"]


@pytest.mark.asyncio
async def test_a_retried_alert_runs_its_first_phase_and_stays_bound(retried, db, scripted_pool):  # noqa: F811
    _admin, accepted, attempt_id = retried
    attempt, run, session, node, target = await _turn_state(db, attempt_id)
    assert (run.status, run.waiting_kind) == ("running", None), run.node_state
    assert [job.session_id for job in scripted_pool] == [session.id]
    event = await db.get(WebhookEvent, accepted["event_id"], populate_existing=True)
    assert event.task_run_id == attempt.id  # the finished retry replaced the failed attempt on the delivery
    assert await _continuation_refusal(db, run, session, node, target) is None


@pytest.mark.asyncio
async def test_a_retry_without_its_own_delivery_or_failed_attempt_is_refused(retried, db):
    admin, accepted, attempt_id = retried
    attempt, run, session, node, target = await _turn_state(db, attempt_id)
    assert await _continuation_refusal(db, run, session, node, target) is None
    failed = await db.get(FailedTaskRun, attempt.trigger_id)
    first = await db.get(TaskRun, accepted["task_run_id"])
    alert = attempt.input_["inbound_alert"]
    for row, field, forged in (
        (attempt, "trigger_id", "missing"),
        (attempt, "trigger_type", "manual"),
        (attempt, "started_by", admin.id),
        (attempt, "input_", {**attempt.input_, "inbound_alert": {**alert, "event_id": "another"}}),
        (attempt, "input_", {**attempt.input_, "inbound_alert": {**alert, "webhook_id": "another"}}),
        (first, "started_by", admin.id),
        (failed, "task_run_id", attempt.id),
    ):
        original = getattr(row, field)
        setattr(row, field, forged)
        await db.flush()
        assert await _continuation_refusal(db, run, session, node, target) is not None, field
        setattr(row, field, original)
        await db.flush()
    assert await _continuation_refusal(db, run, session, node, target) is None


@pytest.mark.asyncio
async def test_a_refused_turn_names_its_cause_and_never_starts(client, db):
    from app.services.workflow_runs.runtime_target.device_wait import wait_refused

    admin, task, hook_id, accepted = await _deliver(db)
    await _execute(task.id, accepted["task_run_id"], "webhook", hook_id)
    _attempt, run, session, node, target = await _turn_state(db, accepted["task_run_id"])
    actor = await db.get(User, session.user_id)

    async def start(*_args):
        raise AssertionError("a refused turn never reaches the runner")

    async def reason() -> str:
        return (await start_run_turn(db, run, node, session, target, start))[0].reason

    hook = await db.get(Webhook, hook_id)
    hook.is_active = False
    await db.flush()
    assert await reason() == "alert_turn_not_permitted"
    wait_refused(db, run, node_id=node.id, reason="alert_turn_not_permitted", thread_target=target)
    question = run.node_state["waiting"]["question"]
    assert "webhook" in question and "Workspace does not exist" not in question
    assert "Change where the run executes" not in question  # another runtime does not repair the binding
    hook.is_active = True

    actor.is_active = False
    await db.flush()
    assert await reason() == "inactive_identity"
    actor.is_active = True

    actor.account_type = "human"  # a person who only reads the run
    await db.flush()
    assert await reason() == "run_read_only"

    session.project_id = None  # another or no Workspace: the answer stays the one that reveals nothing
    await db.flush()
    assert await reason() == "project_not_found"
    assert admin.id == run.requested_by
