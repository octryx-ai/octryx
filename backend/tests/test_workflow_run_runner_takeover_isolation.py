"""One run that fails while a replacement runner takes over never costs the other waiting runs their turn."""

import copy

import pytest
from sqlalchemy import func, select

from app.models import DeviceJob, SafeModeState, UserDevice, WorkflowRun, WorkflowRunEvent
from app.services.devices.hub import device_hub
from app.services.workflow_runs.octryx import continuation
from app.services.workflow_runs.runtime_target.device_wait import resume_for_device
from app.services.workflow_runs.runtime_target.switch import change_runtime
from tests.devices.test_runner_pool import Connected, _enroll, _runners_on  # noqa: F401 - autouse fixture
from tests.own_session_support import own_sessions  # noqa: F401 - used by name
from tests.workflow_run_octryx_continuation_support import _confirm, _device_run, _jobs

pytestmark = [pytest.mark.asyncio, pytest.mark.usefixtures("own_sessions")]


async def _connected_runner(client, db, name):
    runner = await db.get(UserDevice, (await _enroll(client, db, name=name)).json()["device"]["id"])
    device_hub._connections[runner.id] = Connected(runner.id)
    runner.engines, runner.max_parallel_jobs = ["codex"], 10
    await db.flush()
    return runner


async def _disconnect(db, runner):
    device_hub._connections.pop(runner.id, None)
    runner.last_seen_at = None
    await db.flush()


async def _pooled_run(db):
    admin, _device, thread, run = await _device_run(db)
    await change_runtime(db, run, user=admin, raw={"kind": "server"})
    return admin, thread, run


async def _waiting_on(db, runner, count):
    runs = [await _pooled_run(db) for _ in range(count)]
    await _disconnect(db, runner)
    for admin, _thread, run in runs:
        await _confirm(db, run, admin)
        assert run.node_state["waiting"]["reason"] == "device_offline"
        assert run.node_state["waiting"]["device_id"] == runner.id
    await db.flush()
    return [(thread, run) for _admin, thread, run in runs]


async def _stored(db, thread, run):
    # What the database holds, not what the session remembers.
    await db.refresh(run)
    await db.refresh(thread)
    events = await db.scalar(select(func.count()).select_from(WorkflowRunEvent).where(
        WorkflowRunEvent.run_id == run.id))
    return copy.deepcopy((run.status, run.waiting_kind, run.node_state, run.context, run.state_version,
                          thread.metadata_, events))


def _fail_after_the_turn_started(monkeypatch, failing_id, *, in_database=False):
    original = continuation.continue_on_device

    async def failing(db, run):
        started = await original(db, run)
        if run.id != failing_id:
            return started
        assert started  # the switch, the job and its events exist by now: all of it has to go
        if in_database:
            db.add(WorkflowRunEvent(run_id=None, kind="broken"))
            await db.flush()
        raise RuntimeError("unexpected")

    monkeypatch.setattr(continuation, "continue_on_device", failing)
    return original


@pytest.mark.parametrize("in_database", [False, True])
@pytest.mark.parametrize("position", [0, 1, 2])
async def test_a_failed_takeover_leaves_no_trace_and_the_other_runs_move(client, db, monkeypatch, position,
                                                                         in_database):
    old = await _connected_runner(client, db, "runner-a")
    waiting = await _waiting_on(db, old, 3)
    replacement = await _connected_runner(client, db, "runner-b")
    failed_thread, failed = waiting[position]
    before = await _stored(db, failed_thread, failed)
    original = _fail_after_the_turn_started(monkeypatch, failed.id, in_database=in_database)

    others = [pair for pair in waiting if pair[1] is not failed]
    assert sorted(await resume_for_device(db, replacement.id)) == sorted(run.id for _thread, run in others)
    for thread, run in others:
        await db.refresh(run)
        [job] = await _jobs(db, thread)
        assert job.device_id == replacement.id and run.status == "running"
        assert run.context["runtime_target"]["device_id"] == replacement.id
    assert await _stored(db, failed_thread, failed) == before
    assert not await _jobs(db, failed_thread)

    monkeypatch.setattr(continuation, "continue_on_device", original)
    assert await resume_for_device(db, replacement.id) == [failed.id]  # the next check retries it alone
    [job] = await _jobs(db, failed_thread)
    assert job.device_id == replacement.id


async def test_a_failed_resume_on_the_runner_itself_keeps_the_takeovers(client, db, monkeypatch):
    replacement = await _connected_runner(client, db, "runner-b")
    [(own_thread, own)] = await _waiting_on(db, replacement, 1)
    old = await _connected_runner(client, db, "runner-a")
    [(moved_thread, moved)] = await _waiting_on(db, old, 1)
    device_hub._connections[replacement.id] = Connected(replacement.id)
    before = await _stored(db, own_thread, own)
    _fail_after_the_turn_started(monkeypatch, own.id)

    assert await resume_for_device(db, replacement.id) == [moved.id]
    assert [job.device_id for job in await _jobs(db, moved_thread)] == [replacement.id]
    assert await _stored(db, own_thread, own) == before
    assert not await _jobs(db, own_thread)


async def test_a_personal_device_run_stays_put_beside_a_failed_takeover(client, db, monkeypatch):
    old = await _connected_runner(client, db, "runner-a")
    [(_failed_thread, failed)] = await _waiting_on(db, old, 1)
    admin, device, thread, personal = await _device_run(db)
    device_hub._connections.pop(device.id)
    await _confirm(db, personal, admin)
    replacement = await _connected_runner(client, db, "runner-b")
    before = await _stored(db, thread, personal)
    _fail_after_the_turn_started(monkeypatch, failed.id)

    assert await resume_for_device(db, replacement.id) == []
    assert await _stored(db, thread, personal) == before
    assert personal.node_state["waiting"]["device_id"] == device.id


async def test_the_caller_still_owns_the_transaction(client, db):
    old = await _connected_runner(client, db, "runner-a")
    [(thread, run)] = await _waiting_on(db, old, 1)
    replacement = await _connected_runner(client, db, "runner-b")
    await db.commit()
    run_id, thread_id, replacement_id = run.id, thread.id, replacement.id
    assert await resume_for_device(db, replacement_id) == [run_id]
    await db.rollback()
    stored = await db.get(WorkflowRun, run_id, populate_existing=True)
    assert stored.status == "waiting" and stored.node_state["waiting"]["device_id"] != replacement_id
    assert not (await db.execute(select(DeviceJob).where(DeviceJob.session_id == thread_id))).scalars().all()


async def test_an_emergency_stop_starts_no_turn_on_the_replacement(client, db):
    old = await _connected_runner(client, db, "runner-a")
    [(thread, run)] = await _waiting_on(db, old, 1)
    replacement = await _connected_runner(client, db, "runner-b")
    db.add(SafeModeState(project_id=run.project_id, state="active", reason="ticket storm"))
    await db.flush()
    await resume_for_device(db, replacement.id)
    assert not await _jobs(db, thread)
