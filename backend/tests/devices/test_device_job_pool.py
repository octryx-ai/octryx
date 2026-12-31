"""A thread's listed jobs say whether they ran on the server runners, so the chat reopens on the pool."""

from __future__ import annotations

import pytest
from sqlalchemy import select

from app.models import DeviceJob, Project, UserDevice
from app.services.devices.hub import device_hub
from app.services.devices.runner_pool import job_on_pool
from tests.devices.device_support import chat_session, device_with_grant
from tests.devices.test_runner_pool import Connected, _enroll, _pool_send, _runners_on  # noqa: F401


async def _listed(client, headers, session_id):
    response = await client.get("/api/v1/device-jobs", params={"session_id": session_id}, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()["items"]


@pytest.mark.asyncio
async def test_a_pool_job_is_marked_while_it_waits_and_on_its_runner(client, db, auth_headers, auth_user):
    runner = await db.get(UserDevice, (await _enroll(client, db)).json()["device"]["id"])
    device_hub._connections[runner.id] = Connected(runner.id)
    runner.paused = True
    await db.flush()
    project = (await db.execute(select(Project).where(Project.name == "acme-orders"))).scalar_one()
    sent = await _pool_send(client, auth_headers, project.id)
    assert sent.status_code == 200, sent.text
    job = (await db.execute(select(DeviceJob).where(DeviceJob.owner_user_id == auth_user.id))).scalar_one()
    [waiting] = await _listed(client, auth_headers, job.session_id)
    assert (waiting["device_id"], waiting["pool"]) == (None, True)

    job.device_id, job.status = runner.id, "idle"
    await db.flush()
    [ran] = await _listed(client, auth_headers, job.session_id)
    assert (ran["device_id"], ran["pool"]) == (runner.id, True)


@pytest.mark.asyncio
async def test_a_persons_device_is_never_marked_as_the_pool(client, db, auth_headers, auth_user):
    device, _ = await device_with_grant(db, auth_user)
    session = await chat_session(db, auth_user)
    job = DeviceJob(device_id=device.id, owner_user_id=auth_user.id, session_id=session.id,
                    workspace_id=session.project_id, folder="/src", profile="governed", status="idle")
    db.add(job)
    await db.flush()
    [listed] = await _listed(client, auth_headers, session.id)
    assert (listed["device_id"], listed["pool"]) == (device.id, False)
    assert await job_on_pool(db, job, None) is False  # its device row is gone: still not the pool
