"""A turn that waited to be sent is held when its run's definition was altered or lost before the dispatch."""

from __future__ import annotations

import copy

import pytest
from sqlalchemy import select, update

from app.models import FlowDefinitionVersion, WorkflowRun
from app.services.session import message_dispatch
from app.services.workflow_runs import server_continuation as server
from app.services.workflow_runs.handoff import lifecycle
from app.services.workflow_runs.octryx import continuation_marker as device_marker
from app.services.workflow_runs.octryx.continuation import continue_on_device
from app.services.workflow_runs.pause import continue_run
from app.services.workflow_runs.records import WorkflowRunError
from app.services.workflow_runs.runtime_target.device_wait import resume_for_device
from tests.own_session_support import own_sessions  # noqa: F401 - used by name
from tests.scripted_pool_support import scripted_pool  # noqa: F401 - used by name
from tests.test_workflow_turn_ownership import _pending_server_run
from tests.workflow_run_octryx_continuation_support import _confirm, _device_run, _hub, _jobs  # noqa: F401

pytestmark = [pytest.mark.asyncio, pytest.mark.usefixtures("own_sessions", "scripted_pool")]

PIN = "definition_pin"
CHANGES = [("altered", "definition_changed"), ("missing", "definition_missing")]


@pytest.fixture
def sent(monkeypatch) -> list[str]:
    calls: list[str] = []

    async def send(_db, *, session_id, **_kwargs):
        calls.append(session_id)

    monkeypatch.setattr(message_dispatch, "send_session_message", send)
    return calls


async def _store(db, version_id: str, definition: dict) -> None:
    await db.execute(update(FlowDefinitionVersion).where(FlowDefinitionVersion.id == version_id)
                     .values(definition_json=definition).execution_options(synchronize_session=False))


async def _change(db, run, change: str) -> tuple[str, dict]:
    version_id = run.flow_definition_version_id
    original = copy.deepcopy((await db.execute(select(FlowDefinitionVersion.definition_json).where(
        FlowDefinitionVersion.id == version_id))).scalar_one())
    if change == "altered":
        altered = copy.deepcopy(original)
        next(node for node in altered["nodes"] if node["id"] == "work")["label"] = "Something else"
        await _store(db, version_id, altered)
    else:
        await db.execute(update(WorkflowRun).where(WorkflowRun.id == run.id).values(flow_definition_version_id=None))
    await db.commit()
    await db.refresh(run)
    return version_id, original


def _assert_held(run, code: str, key: str) -> None:
    assert (run.status, run.pause_reason, run.current_node_id) == ("paused", "needs_configuration", "work")
    assert run.node_state["pause"]["code"] == code
    assert run.node_state["pause"]["resume"] == {"kind": "restart", "node_id": "work"}
    assert key not in run.context


async def _waiting_device_run(db):
    admin, device, thread, run = await _device_run(db)
    device.paused = True
    await db.flush()
    await _confirm(db, run, admin)
    assert (run.status, run.waiting_kind) == ("waiting", "waiting_for_device")
    assert run.context[device_marker.CONTEXT_KEY]["state"] == "pending" and await _jobs(db, thread) == []
    device.paused = False
    await db.commit()
    return admin, device, thread, run


async def _refuse(_db, _run):
    raise WorkflowRunError("stale_owner", "The receiver lost its rights.", 403)


@pytest.mark.parametrize(("change", "code"), CHANGES)
async def test_a_pending_server_turn_is_held(db, sent, change, code):
    _, _, thread, run = await _pending_server_run(db)
    await _change(db, run, change)
    await server.start_pending_turn(thread.id)
    await db.refresh(run)
    assert sent == []
    _assert_held(run, code, server.CONTEXT_KEY)


@pytest.mark.parametrize("legacy", [False, True])
async def test_an_intact_or_legacy_server_turn_is_sent_once(db, sent, legacy):
    _, _, thread, run = await _pending_server_run(db)
    if legacy:
        run.context = {key: value for key, value in run.context.items() if key != PIN}
    await db.commit()
    for _ in range(2):
        await server.start_pending_turn(thread.id)
    await db.refresh(run)
    assert sent == [thread.id]
    assert run.status == "running" and run.context[server.CONTEXT_KEY]["state"] == server.STATE_STARTED


async def test_a_marker_of_an_earlier_pass_is_dropped_without_a_pause(db, sent):
    _, _, thread, run = await _pending_server_run(db)
    run.node_state = {**run.node_state, "entry": 3}
    await _change(db, run, "altered")
    await server.start_pending_turn(thread.id)
    await db.refresh(run)
    assert sent == [] and run.status == "running" and server.CONTEXT_KEY not in run.context


@pytest.mark.parametrize(("change", "code"), CHANGES)
async def test_a_turn_waiting_for_its_device_is_held(db, change, code):
    _, device, thread, run = await _waiting_device_run(db)
    await _change(db, run, change)
    await resume_for_device(db, device.id)
    assert await _jobs(db, thread) == []
    _assert_held(run, code, device_marker.CONTEXT_KEY)


@pytest.mark.parametrize("legacy", [False, True])
async def test_an_intact_or_legacy_device_turn_starts(db, legacy):
    _, device, thread, run = await _waiting_device_run(db)
    if legacy:
        run.context = {key: value for key, value in run.context.items() if key != PIN}
        await db.commit()
    assert await resume_for_device(db, device.id) == [run.id]
    assert len(await _jobs(db, thread)) == 1 and run.context[device_marker.CONTEXT_KEY]["state"] == "started"


async def test_a_held_device_turn_starts_once_its_definition_is_restored(db):
    admin, device, thread, run = await _waiting_device_run(db)
    version_id, original = await _change(db, run, "altered")
    await resume_for_device(db, device.id)
    await continue_run(db, run, user=admin, k=1, is_admin=True)
    assert run.status == "paused" and await _jobs(db, thread) == []
    await _store(db, version_id, original)
    await db.commit()
    await continue_run(db, run, user=admin, k=1, is_admin=True)
    assert run.status == "running" and len(await _jobs(db, thread)) == 1


async def test_a_stale_receiver_neither_sends_nor_pauses_a_server_turn(db, sent, monkeypatch):
    _, _, thread, run = await _pending_server_run(db)
    await _change(db, run, "altered")
    monkeypatch.setattr(lifecycle, "guard_receiver", _refuse)
    await server.start_pending_turn(thread.id)
    await db.refresh(run)
    assert sent == [] and run.status == "running"
    assert run.context[server.CONTEXT_KEY]["state"] == server.STATE_PENDING


async def test_a_stale_receiver_neither_sends_nor_pauses_a_device_turn(db, monkeypatch):
    _, _, thread, run = await _waiting_device_run(db)
    await _change(db, run, "altered")
    monkeypatch.setattr(lifecycle, "guard_receiver", _refuse)
    with pytest.raises(WorkflowRunError, match="lost its rights"):
        await continue_on_device(db, run)
    assert run.status == "waiting" and await _jobs(db, thread) == []


async def test_an_intact_definition_never_replaces_a_revoked_right(db):
    admin, device, thread, run = await _waiting_device_run(db)
    admin.is_active = False
    await db.commit()
    await resume_for_device(db, device.id)
    assert await _jobs(db, thread) == []
    assert run.status == "waiting" and run.node_state["waiting"]["reason"] == "inactive_identity"
