"""Session and turn identity across reconnects and automatic workflow transitions."""

import pytest
from starlette.websockets import WebSocketDisconnect

from app.services.auth.tokens import create_session_stream_token
from app.services.devices.jobs import start_turn
from app.services.session.stream import serve_session_stream_websocket, session_stream_manager
from tests.scripted_pool_support import scripted_pool  # noqa: F401
from tests.test_workflow_run_turn_offers import _ChatSocket, _continued, _replay
from tests.workflow_run_octryx_continuation_support import _confirm, _device_run, _hub, _jobs  # noqa: F401

pytestmark = [pytest.mark.asyncio, pytest.mark.usefixtures("scripted_pool")]


async def test_reused_idle_job_does_not_replay_a_manual_turn_as_a_workflow_offer(db):
    admin, device, thread, _, job = await _continued(db)
    initial = job.turn_id
    job.status = "idle"
    await db.flush()
    manual = await start_turn(db, owner_user_id=admin.id, device=device, session_id=thread.id,
                              workspace_id=thread.project_id, folder=job.folder, profile=job.profile, prompt="Next")
    assert manual.id == job.id and manual.turn_id != initial
    assert await _replay(db, thread.id) == []


async def test_disabled_owner_cannot_resume_a_session_with_a_previously_issued_token(db):
    admin, _, thread, _, _ = await _continued(db)
    token = create_session_stream_token(user_id=admin.id, session_id=thread.id)
    admin.is_active = False
    await db.commit()
    socket = _ChatSocket(token=token, after="0")
    await serve_session_stream_websocket(db=db, session_id=thread.id, websocket=socket)
    assert socket.closed and socket.closed[0] == 1008 and not socket.sent


async def test_disconnect_during_handshake_does_not_leave_a_subscriber(db):
    admin, _, thread, _, _ = await _continued(db)
    await db.commit()

    class LostSocket(_ChatSocket):
        async def send_json(self, payload):
            raise WebSocketDisconnect

    socket = LostSocket(token=create_session_stream_token(user_id=admin.id, session_id=thread.id))
    await serve_session_stream_websocket(db=db, session_id=thread.id, websocket=socket)
    assert thread.id not in session_stream_manager._subscribers


@pytest.mark.parametrize("disabled", ["owner", "workspace"])
async def test_revocation_prevents_an_automatic_turn_after_device_reconnect(db, disabled):
    from app.models import Project
    from app.services.devices.hub import device_hub
    from app.services.workflow_runs.runtime_target.device_wait import resume_for_device

    admin, device, thread, run = await _device_run(db)
    connection = device_hub._connections.pop(device.id)
    await _confirm(db, run, admin)
    assert run.waiting_kind == "waiting_for_device"
    subject = admin if disabled == "owner" else await db.get(Project, thread.project_id)
    subject.is_active = False
    await db.flush()
    device_hub._connections[device.id] = connection
    await resume_for_device(db, device.id)
    assert not await _jobs(db, thread)
    assert run.status == "waiting"


async def test_offer_waiting_for_a_runner_covers_only_the_first_assigned_turn(db):
    from app.services.devices.jobs import wait_for_runner
    from app.services.devices.turn_offers import record_turn_offer

    admin, device, thread, _ = await _device_run(db)
    params = dict(owner_user_id=admin.id, session_id=thread.id, workspace_id=thread.project_id)
    waiting = await wait_for_runner(db, **params, prompt="Start")
    await record_turn_offer(db, waiting)
    target = dict(**params, device=device, folder="/work", profile="governed")
    assigned = await start_turn(db, **target, prompt="Start", waiting=waiting)
    [offer] = await _replay(db, thread.id)
    assert offer["job"]["turn_id"] == assigned.turn_id
    assigned.status = "idle"
    await db.flush()
    await start_turn(db, **target, prompt="Next")
    assert not await _replay(db, thread.id)
