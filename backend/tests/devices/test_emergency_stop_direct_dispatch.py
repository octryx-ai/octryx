"""An emergency stop holds direct device and runner turns: none starts, none already stored is offered."""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import func, select

from app.models import DeviceJob, LocalClaudeSession, Message, Project, SafeModeState, UserDevice
from app.services.devices.hub import device_hub
from app.services.devices.jobs_channel import DeviceJobHandlers
from app.services.devices.local_sessions import apply_report
from tests.devices.device_support import device_with_grant
from tests.devices.test_device_chat_send import FOLDER, _send
from tests.devices.test_local_sessions import _mac, _report, _web
from tests.devices.test_runner_pool import Connected, _enroll, _pool_send, _runners_on  # noqa: F401 - autouse fixture

pytestmark = pytest.mark.asyncio


async def _project(db):
    return (await db.execute(select(Project).where(Project.name == "acme-orders"))).scalar_one()


async def _hold(db, project_id):
    state = SafeModeState(project_id=project_id, state="active", reason="ticket storm")
    db.add(state)
    await db.flush()
    return state


async def _count(db, model):
    return (await db.execute(select(func.count()).select_from(model))).scalar_one()


async def _device_body(db, user, project):
    device, _ = await device_with_grant(db, user)
    device_hub._connections[device.id] = Connected(device.id)
    return device, {**_send(device_id=device.id, folder=f"{FOLDER}/service"), "project_id": project.id}


@pytest.mark.parametrize("scope", ["workspace", "platform"])
async def test_a_device_send_is_refused_and_stores_nothing_until_resume(client, db, auth_headers, auth_user, scope):
    project = await _project(db)
    _device, body = await _device_body(db, auth_user, project)
    state = await _hold(db, project.id if scope == "workspace" else None)
    refused = await client.post("/chat/api/send", json=body, headers=auth_headers)
    assert (refused.status_code, refused.json()["detail"]["reason"]) == (409, "emergency_stop"), refused.text
    assert "emergency stop" in refused.json()["detail"]["message"]
    assert (await _count(db, DeviceJob), await _count(db, Message)) == (0, 0)
    state.state = "off"
    await db.flush()
    assert (await client.post("/chat/api/send", json=body, headers=auth_headers)).status_code == 200


async def test_another_workspaces_stop_does_not_hold_a_device_send(client, db, auth_headers, auth_user):
    other = Project(id=str(uuid.uuid4()), name="Elsewhere", is_active=True, config={})
    db.add(other)
    await db.flush()
    await _hold(db, other.id)
    _device, body = await _device_body(db, auth_user, await _project(db))
    assert (await client.post("/chat/api/send", json=body, headers=auth_headers)).status_code == 200


async def test_a_free_runner_takes_no_direct_turn(client, db, auth_headers):
    runner = await db.get(UserDevice, (await _enroll(client, db)).json()["device"]["id"])
    device_hub._connections[runner.id] = Connected(runner.id)
    project = await _project(db)
    await _hold(db, project.id)
    refused = await _pool_send(client, auth_headers, project.id)
    assert (refused.status_code, refused.json()["detail"]["reason"]) == (409, "emergency_stop"), refused.text
    assert await _count(db, DeviceJob) == 0


async def test_a_turn_stored_just_before_the_stop_is_offered_only_after_resume(client, db, auth_headers, auth_user):
    project = await _project(db)
    device, body = await _device_body(db, auth_user, project)
    assert (await client.post("/chat/api/send", json=body, headers=auth_headers)).status_code == 200
    state = await _hold(db, project.id)
    connection = device_hub._connections[device.id]
    job = (await db.execute(select(DeviceJob))).scalar_one()
    await DeviceJobHandlers().tick(db, connection)
    assert job.turn_state == "pending" and "job_offer" not in [kind for kind, _body in connection.sent]
    job.stop_state = "pending"
    await db.flush()
    await DeviceJobHandlers().tick(db, connection)
    assert [kind for kind, _body in connection.sent] == ["cancel"]  # a stop still reaches the device
    state.state = "off"
    await db.flush()
    await DeviceJobHandlers().tick(db, connection)
    assert job.turn_state == "sent" and connection.sent[-1][0] == "job_offer"


async def test_taking_over_a_local_session_is_held(client, db, monkeypatch):
    user, device = await _mac(db, f"held-{uuid.uuid4().hex[:6]}")
    await apply_report(db, device, _report())
    await _hold(db, None)
    await db.commit()
    local = (await db.execute(select(LocalClaudeSession).where(LocalClaudeSession.device_id == device.id))).scalar_one()
    monkeypatch.setattr(device_hub, "reachable", lambda _device: True)
    refused = await client.post(f"/api/v1/mobile/local-sessions/{local.id}/messages", json={"message": "Go on"},
                                headers=_web(user))
    assert (refused.status_code, refused.json()["reason"]) == (409, "emergency_stop"), refused.text
    assert await _count(db, DeviceJob) == 0
