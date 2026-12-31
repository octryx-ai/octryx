"""A device session's run target comes from the job the device works on now, never from an ended one."""

from __future__ import annotations

import pytest

from app.models import DeviceJob
from app.services.workflow_runs.octryx.attach import session_runtime_target
from tests.devices.device_support import chat_session, device_with_grant, user_named


@pytest.mark.asyncio
@pytest.mark.parametrize(("status", "active"), [
    (DeviceJob.STATUS_OFFERED, True), (DeviceJob.STATUS_RUNNING, True),
    (DeviceJob.STATUS_WAITING, False), ("idle", False), ("closed", False),
])
async def test_only_an_active_job_names_the_folder(db, status, active):
    user = await user_named(db, "runtime-target-owner")
    device, _refresh = await device_with_grant(db, user)
    thread = await chat_session(db, user)
    db.add(DeviceJob(device_id=device.id, owner_user_id=user.id, session_id=thread.id, workspace_id=thread.project_id,
                     folder="/home/sample/src", profile="governed", status=status))
    await db.flush()

    target = await session_runtime_target(db, gateway_session=thread, grant_id=device.grant_id, requested="device")

    named = {"device_id": device.id, "folder": "/home/sample/src", "profile": "governed", "model": ""}
    assert target == {"kind": "device", **(named if active else {})}
