"""Workflow dispatch through the registered device and server runner paths."""

import pytest

from app.services.agent_gateway.engine_policy import set_person_choice
from app.services.workflow_runs import server_continuation as server
from app.services.workflow_runs.octryx.continuation_marker import CONTEXT_KEY
from tests.devices.test_agent_runtime_pool import _runner, _runners_on  # noqa: F401
from tests.own_session_support import own_sessions  # noqa: F401 - used by name
from tests.workflow_run_octryx_continuation_support import _confirm, _device_run, _jobs

pytestmark = pytest.mark.asyncio


@pytest.mark.parametrize(("location", "engine"), [
    ("device", "claude_code"), ("device", "codex"), ("server", "codex"),
])
async def test_phase_records_actual_engine_and_location_and_stops_the_turn(client, db, location, engine):
    from app.services.devices.job_events import apply_event
    from app.services.workflow_runs.pause import abort_run

    if location == "server":
        runner, _ = await _runner(client, db)
        runner.engines = ["codex"]
    admin, device, thread, run = await _device_run(db, on_device=location == "device")
    await set_person_choice(db, user_id=admin.id, engine=engine, workspace_id=thread.project_id)
    await _confirm(db, run, admin)
    [job] = await _jobs(db, thread)
    assert job.device_id == (device.id if location == "device" else runner.id)
    assert job.engine == engine
    marker = run.context[CONTEXT_KEY]
    assert (marker["engine"], marker["location"]) == (engine, location)
    assert (marker["job_id"], marker["turn_id"]) == (job.id, job.turn_id)
    await apply_event(db, job, "job_accepted", {"turn_id": job.turn_id}, limits={})
    await abort_run(db, run, user=admin, reason="cancel this workflow")
    assert run.status == "stopped" and job.stop_state == "pending"


async def test_server_phase_waits_when_claude_code_is_explicitly_requested(client, db):
    runner, _ = await _runner(client, db)
    runner.engines = ["codex"]
    admin, _, thread, run = await _device_run(db, on_device=False)
    await set_person_choice(db, user_id=admin.id, engine="claude_code", workspace_id=thread.project_id)
    await _confirm(db, run, admin)
    assert run.waiting_kind == "waiting_for_device"
    assert run.node_state["waiting"]["reason"] == "device_engine_missing"
    assert not await _jobs(db, thread)


async def test_server_schedule_is_not_published_at_savepoint_release(db, monkeypatch):
    scheduled = []
    monkeypatch.setattr(server, "schedule_continuation", scheduled.append)
    server._after_commit(db, "outer")
    async with db.begin_nested():
        server._after_commit(db, "inner")
    assert scheduled == []
    await db.rollback()
    assert scheduled == []


async def test_server_savepoint_rollback_preserves_the_outer_schedule(db, monkeypatch):
    scheduled = []
    monkeypatch.setattr(server, "schedule_continuation", scheduled.append)
    server._after_commit(db, "outer")
    with pytest.raises(ValueError):
        async with db.begin_nested():
            server._after_commit(db, "inner")
            raise ValueError
    await db.commit()
    assert scheduled == ["outer"]


async def test_nested_server_schedules_merge_once_into_the_outer_commit(db, monkeypatch):
    scheduled = []
    monkeypatch.setattr(server, "schedule_continuation", scheduled.append)
    server._after_commit(db, "outer")
    async with db.begin_nested():
        async with db.begin_nested():
            server._after_commit(db, "inner")
            server._after_commit(db, "outer")
    assert scheduled == []
    await db.commit()
    assert scheduled == ["outer", "inner"]


async def test_an_old_workflow_cannot_stop_a_new_turn_on_a_reused_job(db):
    from app.services.devices.job_events import apply_event
    from app.services.workflow_runs.pause import abort_run

    admin, _, thread, run = await _device_run(db)
    await _confirm(db, run, admin)
    [job] = await _jobs(db, thread)
    await apply_event(db, job, "job_accepted", {"turn_id": job.turn_id}, limits={})
    job.turn_id = "another-turn"
    await db.flush()
    await abort_run(db, run, user=admin, reason="cancel this workflow")
    assert run.status == "stopped"
    assert not job.stop_state


async def test_phase_handoff_rejects_another_turn_of_the_same_job():
    from types import SimpleNamespace

    from app.services.devices.job_state import STATUS_RUNNING
    from app.services.workflow_runs.octryx.continuation import THEN_KEY, _carried_into

    marker = {THEN_KEY: "next", "state": "started", "job_id": "job", "turn_id": "previous"}
    busy = SimpleNamespace(id="job", turn_id="new", status=STATUS_RUNNING)
    run = SimpleNamespace(context={}, node_state={"entry": 2})
    assert not _carried_into(run, SimpleNamespace(id="next"), marker, busy)
    assert not run.context


async def test_server_target_keeps_explicit_model_through_pool_admission(client, db, auth_user, monkeypatch):
    from app.services.devices import device_models
    from app.services.workflow_runs.runtime_target.target import validate_target

    runner, project = await _runner(client, db)
    seen = []

    async def admit(db, *, model, device_id, **kwargs):
        seen.append((model, device_id))
        return "approved-alias", None

    monkeypatch.setattr(device_models, "admitted_device_model", admit)
    target = await validate_target(db, user=auth_user, project_id=project.id,
                                   raw={"kind": "server", "model": "requested-model"})
    assert seen == [("requested-model", runner.id)]
    assert target["model"] == "approved-alias"
    assert target["model_requested"] == "requested-model"


@pytest.mark.parametrize("turn_count", [1, 2])
async def test_stop_of_queued_marker_only_cancels_first_assignment(db, turn_count):
    from app.services.devices.job_events import apply_event
    from app.services.workflow_runs.runtime_target.control import stop_main_turn

    admin, _, thread, run = await _device_run(db)
    await _confirm(db, run, admin)
    [job] = await _jobs(db, thread)
    await apply_event(db, job, "job_accepted", {"turn_id": job.turn_id}, limits={})
    run.context = {**run.context, CONTEXT_KEY: {"job_id": job.id, "turn_id": None}}
    job.turn_count = turn_count
    await db.flush()
    await stop_main_turn(db, run, actor_id=admin.id)
    assert bool(job.stop_state) == (turn_count == 1)


@pytest.mark.usefixtures("own_sessions")
@pytest.mark.parametrize("pooled", [True, False])
async def test_only_a_managed_pool_wait_can_move_to_a_replacement_runner(client, db, pooled):
    from app.services.devices.hub import device_hub
    from app.services.workflow_runs.runtime_target.device_wait import resume_for_device
    from app.services.workflow_runs.runtime_target.switch import change_runtime

    admin, device, thread, run = await _device_run(db)
    if pooled:
        old, _ = await _runner(client, db)
        old.engines = ["codex"]
        await change_runtime(db, run, user=admin, raw={"kind": "server"})
        assert run.context["runtime_target"]["device_id"] == old.id
    device_hub.clear()
    if pooled:
        old.last_seen_at = None
    await db.flush()
    await _confirm(db, run, admin)
    assert run.node_state["waiting"]["reason"] == "device_offline"
    from app.models import UserDevice
    from tests.devices.test_runner_pool import Connected, _enroll

    enrolled = await _enroll(client, db, name="runner-b")
    replacement = await db.get(UserDevice, enrolled.json()["device"]["id"])
    device_hub._connections[replacement.id] = Connected(replacement.id)
    replacement.engines = ["codex"]
    await db.flush()
    assert await resume_for_device(db, replacement.id) == ([run.id] if pooled else [])
    assert await resume_for_device(db, replacement.id) == []
    if pooled:
        [job] = await _jobs(db, thread)
        assert job.device_id == replacement.id and job.engine == "codex"
        assert run.context["runtime_target"]["device_id"] == replacement.id
    else:
        assert run.node_state["waiting"]["device_id"] == device.id
        assert not await _jobs(db, thread)
