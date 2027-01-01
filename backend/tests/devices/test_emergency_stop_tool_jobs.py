"""An emergency stop holds device tool jobs: none is created, none already queued is sent until the resume. Answers and
expiry of existing jobs go on."""

from __future__ import annotations

import uuid
from datetime import timedelta

import pytest
from sqlalchemy import func, select

from app.models import DeviceToolJob, DeviceToolJobArchive, Project, SafeModeState
from app.services.data_access import as_viewer
from app.services.devices import tool_jobs, tree_archive
from tests.devices.device_support import device_with_grant, user_named

pytestmark = pytest.mark.asyncio

STEPS = [{"id": "secrets", "tool": "gitleaks", "args": ["dir", "{archive:files}"]}]


class _Connection:
    def __init__(self, device_id: str) -> None:
        self.device_id, self.tools, self.sent = device_id, {"gitleaks": "8.30.1"}, []

    async def send(self, message_type: str, body: dict) -> None:
        self.sent.append((message_type, body))


@pytest.fixture(autouse=True)
def _archive_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("OCTRYX_DEVICE_ARCHIVE_DIR", str(tmp_path))


async def _workspace(db, **values):
    project = Project(id=str(uuid.uuid4()), name=f"ws-{uuid.uuid4().hex[:6]}", is_active=True, config={}, **values)
    db.add(project)
    await db.flush()
    return project


async def _setup(db, **workspace):
    user = await user_named(db, f"dev-{uuid.uuid4().hex[:6]}")
    device, _ = await device_with_grant(db, user)
    if workspace.get("access_mode") == "private":
        workspace["owner_user_id"] = user.id
    return user, device, await _workspace(db, **workspace)


async def _stop(db, project_id):
    state = SafeModeState(project_id=project_id, state="active", reason="ticket storm")
    db.add(state)
    await db.flush()
    return state


async def _offer(db, device, workspace_id, **changes):
    archive = tree_archive.build_archive([("pay/config.py", b"KEY = 1\n")], name="files")
    values = {"purpose": "check_proof", "candidates": [device.id], "archives": [archive], "steps": STEPS,
              "workspace_id": workspace_id}
    return await tool_jobs.offer(db, **{**values, **changes})


async def _count(db, model):
    return (await db.execute(select(func.count()).select_from(model))).scalar_one()


@pytest.mark.parametrize("scope", ["workspace", "platform"])
async def test_no_job_is_created_during_a_stop(db, scope):
    user, device, project = await _setup(db)
    state = await _stop(db, project.id if scope == "workspace" else None)
    with pytest.raises(tool_jobs.ToolJobHeldError, match="emergency_stop"):
        await _offer(db, device, project.id, requested_by=user.id)
    assert (await _count(db, DeviceToolJob), await _count(db, DeviceToolJobArchive)) == (0, 0)
    state.state = "off"
    await db.flush()
    assert (await _offer(db, device, project.id, requested_by=user.id)).state == "pending"


@pytest.mark.parametrize("scope", ["workspace", "platform"])
async def test_a_queued_job_waits_through_a_reconnect_and_is_sent_after_resume(db, scope):
    _user, device, project = await _setup(db)
    job = await _offer(db, device, project.id)
    state = await _stop(db, project.id if scope == "workspace" else None)
    before, reconnected = _Connection(device.id), _Connection(device.id)
    assert [await tool_jobs.deliver(db, item) for item in (before, reconnected)] == [0, 0]
    await db.refresh(job)
    assert (job.state, job.device_id, before.sent, reconnected.sent) == ("pending", None, [], [])
    state.state = "off"
    await db.flush()
    assert await tool_jobs.deliver(db, reconnected) == 1
    assert [kind for kind, _body in reconnected.sent] == ["tool_job"]


async def test_another_workspaces_stop_holds_only_its_own_jobs(db):
    _user, device, stopped = await _setup(db)
    running = await _workspace(db)
    held, free, unbound = [await _offer(db, device, item) for item in (stopped.id, running.id, None)]
    await _stop(db, stopped.id)
    connection = _Connection(device.id)
    assert await tool_jobs.deliver(db, connection) == 2
    assert {body["job_id"] for _kind, body in connection.sent} == {free.id, unbound.id}
    await db.refresh(held)
    assert held.state == "pending"
    assert (await _offer(db, device, running.id)).state == "pending"


@pytest.mark.parametrize("requester", ["nobody", "service"])
async def test_a_private_workspaces_stop_holds_a_job_its_requester_cannot_see(db, requester):
    # The check proof names no requester and a bot may have no access: the stop must not go unseen.
    owner, device, project = await _setup(db, access_mode="private")
    requested_by = (await user_named(db, "service-bot")).id if requester == "service" else None
    job = await _offer(db, device, project.id, requested_by=requested_by)
    await _stop(db, project.id)
    with pytest.raises(tool_jobs.ToolJobHeldError):
        await _offer(db, device, project.id, requested_by=requested_by)
    connection = _Connection(device.id)
    with as_viewer(owner.id):
        assert await tool_jobs.deliver(db, connection) == 0
    await db.refresh(job)
    assert (job.state, connection.sent) == ("pending", [])


@pytest.mark.parametrize(("message", "state"), [("tool_job_result", "done"), ("tool_job_failed", "failed")])
async def test_a_sent_jobs_answer_is_kept_during_a_stop(db, message, state):
    _user, device, project = await _setup(db)
    job = await _offer(db, device, project.id)
    assert await tool_jobs.deliver(db, _Connection(device.id)) == 1
    await _stop(db, project.id)
    assert await tool_jobs.apply_message(db, device.id, message, {
        "job_id": job.id, "steps": [{"id": "secrets", "status": "ok", "exit": 0}]})
    assert (await tool_jobs.result(db, job.id))["state"] == state


async def test_a_held_job_still_expires(db):
    _user, device, project = await _setup(db)
    job = await _offer(db, device, project.id, timeout_seconds=30)
    state = await _stop(db, project.id)
    job.created_at = job.created_at - timedelta(minutes=5)
    await db.flush()
    connection = _Connection(device.id)
    assert await tool_jobs.deliver(db, connection) == 0
    await db.refresh(job)
    assert job.state == "timeout"
    state.state = "off"
    await db.flush()
    assert await tool_jobs.deliver(db, connection) == 0 and connection.sent == []
