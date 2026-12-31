"""An emergency stop is in force before it touches running work, and every dispatch reads it right before sending."""

from __future__ import annotations

import pytest
from sqlalchemy import select

from app.models import DeviceJob, KillSwitchLog, Project, SafeModeState, WorkExternalAction, WorkItemStateEvent
from app.services.devices.runner_queue import claim_waiting
from app.services.operations import emergency_stop
from app.services.secure_work.action_reconciliation import reconcile_action
from app.services.secure_work.jira.jira_default_states import move_by_status_category
from app.services.workflow_runs.platform import deploy
from app.services.workflow_runs.platform.dispatch import CLASS_PERMISSION
from tests.agent_definition_revision_fixtures import make_project
from tests.devices.test_runner_pool import _pool_send, _runners_on  # noqa: F401 - autouse fixture
from tests.devices.test_runner_queue import _busy_runner
from tests.phased_workflow_fixtures import admin_user
from tests.scripted_pool_support import scripted_pool  # noqa: F401 - fixture
from tests.services.auth.test_emergency_stop import _reloaded, _world
from tests.test_run_moves_jira_item import WITH_REVIEW, _fake_jira, _jira_item
from tests.test_workflow_run_deploy_guard import Jenkins, approve, at_deploy


async def _stop(db, admin, workspace_id):  # needs the client fixture: it binds the stop's own session to the test
    await emergency_stop.stop(db, admin, workspace_id, "ticket storm")


async def _resume(db, admin, workspace_id):
    await emergency_stop.resume_new_starts(db, admin, workspace_id, "incident closed")


@pytest.mark.asyncio
async def test_new_starts_are_held_before_the_first_device_job_is_stopped(client, db, monkeypatch):
    world = await _world(db)
    workspace, real, seen = world["alpha"].id, emergency_stop.stop_active_jobs, []

    async def observed(own, **kwargs):
        seen.append(await emergency_stop.new_starts_held(own, workspace))
        return await real(own, **kwargs)

    monkeypatch.setattr(emergency_stop, "stop_active_jobs", observed)
    await emergency_stop.stop(db, world["lead"], workspace, "ticket storm")
    assert seen == [True]


@pytest.mark.asyncio
async def test_a_failed_device_stop_keeps_the_hold_and_its_audit_entry(client, db, monkeypatch):
    world = await _world(db)
    workspace = world["alpha"].id

    async def crash(*_args, **_kwargs):
        raise RuntimeError("device store unavailable")

    monkeypatch.setattr(emergency_stop, "stop_active_jobs", crash)
    with pytest.raises(RuntimeError, match="device store unavailable"):
        await emergency_stop.stop(db, world["lead"], workspace, "ticket storm")
    await db.rollback()
    assert await emergency_stop.new_starts_held(db, workspace)
    log = (await db.execute(select(KillSwitchLog).where(KillSwitchLog.project_id == workspace))).scalar_one()
    assert (log.details["stage"], log.reason) == ("new_starts_held", "ticket storm")


@pytest.mark.asyncio
async def test_a_stop_turns_a_safe_mode_that_allows_new_runs_into_a_hold(client, db):
    world = await _world(db)
    workspace = world["alpha"].id
    db.add(SafeModeState(project_id=workspace, state="active", block_new_runs=False, reason="watching"))
    await db.commit()
    await emergency_stop.stop(db, world["lead"], workspace, "ticket storm")
    assert await emergency_stop.new_starts_held(db, workspace)


@pytest.mark.asyncio
async def test_a_queued_turn_waits_through_the_stop_and_runs_after_resume(client, db, auth_headers, auth_user):
    runner, project, holder = await _busy_runner(client, db)
    admin = await admin_user(db)
    await _stop(db, admin, project.id)
    # The stop shares this test's session, so its rows are read again.
    runner, holder = await _reloaded(db, runner), await _reloaded(db, holder)
    # A send that was already under way commits its queued turn just after the stop.
    holder.status = "running"
    await db.flush()
    assert (await _pool_send(client, auth_headers, project.id)).status_code == 200
    job = (await db.execute(select(DeviceJob).where(DeviceJob.owner_user_id == auth_user.id))).scalar_one()
    holder.status = "idle"
    await db.flush()

    assert await claim_waiting(db, runner) == []
    await db.refresh(job)
    assert (job.status, job.device_id) == ("waiting_runner", None)
    await _resume(db, admin, project.id)
    assert [taken.id for taken in await claim_waiting(db, runner)] == [job.id]


@pytest.mark.asyncio
async def test_the_default_jira_move_sends_nothing_and_can_be_repeated_after_resume(client, db, monkeypatch):
    calls = _fake_jira(monkeypatch, WITH_REVIEW)
    admin, project = await admin_user(db), await make_project(db)
    item = await _jira_item(db, project_id=project.id)
    await _stop(db, admin, project.id)

    held = await move_by_status_category(db, item, current_user=admin, to_state="review", reason="PR open")
    assert (held["status"], held["reason"]) == ("skipped", "emergency_stop")
    assert (item.work_state, item.source_status) == ("intake", "To Do")
    assert [method for method, _path, _body in calls if method == "POST"] == []
    assert (await db.execute(select(WorkItemStateEvent).where(
        WorkItemStateEvent.work_item_id == item.id))).scalars().all() == []

    await _resume(db, admin, project.id)
    moved = await move_by_status_category(db, item, current_user=admin, to_state="review", reason="PR open")
    assert (moved["status"], moved["jira"]["status"], item.work_state) == ("applied", "executed", "review")


@pytest.mark.asyncio
@pytest.mark.usefixtures("scripted_pool")
async def test_a_deploy_triggers_nothing_and_keeps_its_approval_for_after_resume(client, db, monkeypatch):
    jenkins = Jenkins()

    async def connected(_db, _run):
        return jenkins

    monkeypatch.setattr(deploy, "jenkins_client", connected)
    project = await make_project(db)
    (await db.get(Project, project.id)).config = {"deploy_job": "deploy-prod"}
    run = await at_deploy(db, project.id)
    await approve(db, run)
    admin = await admin_user(db)
    await _stop(db, admin, project.id)

    held = await deploy.run_deploy(db, run, {})
    assert (held.state, held.failure_class, jenkins.triggered) == ("failed", CLASS_PERMISSION, [])
    assert "emergency stop" in held.reason
    await _resume(db, admin, project.id)
    assert (await deploy.run_deploy(db, run, {})).ok and jenkins.triggered == ["deploy-prod"]


@pytest.mark.asyncio
async def test_an_uncertain_write_can_be_reconciled_while_the_stop_holds(client, db):
    admin, project = await admin_user(db), await make_project(db)
    item = await _jira_item(db, project_id=project.id)
    action = WorkExternalAction(
        id="uncertain-write", work_item_id=item.id, active_item_id=item.id, actor_id=admin.id, target="jira",
        state="uncertain", fingerprint="f", receipt={"kind": "transition", "from_state": "intake",
                                                      "to_state": "review", "workflow_id": "w"})
    db.add(action)
    await db.flush()
    await _stop(db, admin, project.id)
    result = await reconcile_action(db, user=admin, item_id=item.id, action_id=action.id,
                                    payload={"outcome": "not_applied", "verified_at_source": True})
    await db.flush()
    action, item = await _reloaded(db, action), await _reloaded(db, item)
    assert (result["state"], action.active_item_id, item.work_state) == ("not_sent", None, "intake")
    assert await emergency_stop.new_starts_held(db, project.id)
