"""Only the turn that drives a workflow pass may end it, and a committed continuation survives a lost process."""

from datetime import timedelta

import pytest

from app.models import DeviceJob
from app.services.devices.job_events import apply_event
from app.services.devices.job_recovery import fail_stalled_turns
from app.services.workflow_runs import server_continuation as server
from app.services.workflow_runs.octryx.continuation_marker import CONTEXT_KEY
from app.services.workflow_runs.runtime_target.device_wait import resume_for_device
from app.time_utils import utc_now
from tests.scripted_pool_support import scripted_pool  # noqa: F401
from tests.test_workflow_run_turn_offers import _continued
from tests.workflow_run_octryx_continuation_support import FOLDER, _device_run, _hub, _jobs  # noqa: F401

pytestmark = [pytest.mark.asyncio, pytest.mark.usefixtures("scripted_pool")]


async def _superseded(db, job: DeviceJob) -> DeviceJob:
    old = DeviceJob(device_id=job.device_id, owner_user_id=job.owner_user_id, session_id=job.session_id,
                    workspace_id=job.workspace_id, folder="/previous", profile=job.profile, status="running",
                    turn_count=1, turn_prompt="Before", turn_state="accepted", turn_id="turn-before",
                    created_at=job.created_at - timedelta(minutes=5))
    db.add(old)
    await db.flush()
    return old


@pytest.mark.parametrize("status", ["success", "error"])
async def test_a_superseded_job_does_not_end_the_current_phase_turn(db, status):
    _, _, thread, run, job = await _continued(db)
    marker = dict(run.context[CONTEXT_KEY])
    old = await _superseded(db, job)
    await apply_event(db, old, "turn_finished", {"turn_id": old.turn_id, "status": status}, limits={})
    assert old.status == "idle"
    assert (run.status, run.context[CONTEXT_KEY]) == ("running", marker)
    assert len(await _jobs(db, thread)) == 2 and job.status == "offered"


async def test_the_current_turn_still_ends_its_phase_after_a_superseded_one(db):
    _, _, _, run, job = await _continued(db)
    old = await _superseded(db, job)
    await apply_event(db, old, "turn_finished", {"turn_id": old.turn_id, "status": "error"}, limits={})
    await apply_event(db, job, "turn_finished", {"turn_id": job.turn_id, "status": "error"}, limits={})
    assert run.status == "paused"


async def test_a_late_end_of_a_stalled_turn_keeps_the_scheduled_retry(db):
    _, device, _, run, job = await _continued(db)
    first = job.turn_id
    await apply_event(db, job, "job_accepted", {"turn_id": first}, limits={})
    await db.flush()
    assert await fail_stalled_turns(db, now=utc_now() + timedelta(hours=2)) == [job]
    assert (run.status, run.context[CONTEXT_KEY]["state"]) == ("waiting", "pending")

    # The platform asked the device to stop the stalled turn, so its answer arrives while the run waits.
    await apply_event(db, job, "turn_finished", {"turn_id": first, "status": "error"}, limits={})
    assert (run.status, run.context[CONTEXT_KEY]["state"]) == ("waiting", "pending")

    waiting = {**run.node_state["waiting"], "retry_after": (utc_now() - timedelta(seconds=1)).isoformat()}
    run.node_state = {**run.node_state, "waiting": waiting}
    await db.flush()
    assert await resume_for_device(db, device.id) == [run.id]
    assert run.status == "running" and run.context[CONTEXT_KEY]["state"] == "started"
    assert job.turn_id != first and job.status == "offered"


async def _pending_server_run(db):
    admin, device, thread, run = await _device_run(db, on_device=False)
    # A run on the plain server target: its thread names no device or runner.
    thread.metadata_ = {key: value for key, value in thread.metadata_.items() if key != "execution_target"}
    run.status, run.waiting_kind, run.current_node_id = "running", None, "work"
    run.node_state = {"node_id": "work", "entry": 2}
    run.context = {**dict(run.context or {}), "runtime_target": {"kind": "server"}, server.CONTEXT_KEY: {
        "node_id": "work", "entry": 2, "state": server.STATE_PENDING}}
    await db.flush()
    return admin, device, thread, run


async def _recovered(db, monkeypatch) -> list[str]:
    from app.services.workflow_runs.sweep import sweep_waiting_runs

    scheduled: list[str] = []
    monkeypatch.setattr(server, "schedule_continuation", scheduled.append)
    await sweep_waiting_runs(db)
    return scheduled


async def test_a_server_turn_lost_between_commit_and_schedule_is_scheduled_again(db, monkeypatch):
    _, _, thread, _ = await _pending_server_run(db)
    assert await _recovered(db, monkeypatch) == [thread.id]


@pytest.mark.parametrize("case", ["started", "earlier_pass", "waiting", "session_running", "job_running",
                                  "owner_disabled", "workspace_disabled", "switched_to_device"])
async def test_recovery_leaves_every_other_run_alone(db, monkeypatch, case):
    from app.models import Project

    admin, device, thread, run = await _pending_server_run(db)
    marker = run.context[server.CONTEXT_KEY]
    if case == "started":
        run.context = {**run.context, server.CONTEXT_KEY: {**marker, "state": server.STATE_STARTED}}
    elif case == "earlier_pass":
        run.context = {**run.context, server.CONTEXT_KEY: {**marker, "entry": 1}}
    elif case == "waiting":
        run.status = "waiting"
    elif case == "session_running":
        thread.status = "running"
    elif case == "job_running":
        db.add(DeviceJob(device_id=device.id, owner_user_id=admin.id, session_id=thread.id, folder=FOLDER,
                         workspace_id=thread.project_id, profile="governed", status="running", turn_count=1,
                         turn_prompt="", turn_state="accepted", turn_id="turn-person"))
    elif case == "switched_to_device":
        thread.metadata_ = {**dict(thread.metadata_ or {}), "execution_target": {"kind": "device"}}
    elif case == "owner_disabled":
        admin.is_active = False
    else:
        (await db.get(Project, thread.project_id)).is_active = False
    await db.flush()
    assert await _recovered(db, monkeypatch) == []
