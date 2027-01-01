"""A device asks right before it saves a run's work in progress: only its own accepted turn of an active run, with every
right still in place and no emergency stop, is allowed; the question itself changes nothing."""

from __future__ import annotations

import uuid
from types import SimpleNamespace

import pytest
from sqlalchemy import func, select

from app.config import get_settings
from app.models import AuditLog, DeviceJob, Project, SafeModeState, Session, UserDevice, WorkflowRun, WorkflowRunEvent
from app.models.runtime.workflow_run import WorkflowRunSession
from app.models.security.oauth_provider import OAuthGrant
from app.models.security.user import UserProject
from app.services.devices.credential import revoke_device_grant
from app.services.devices.hub import device_hub
from app.services.devices.jobs import start_turn
from app.services.oauth_provider import mint_access_token
from app.services.oauth_provider.audiences import DEVICE_AUDIENCE
from tests.devices.device_support import (
    chat_session,
    enable_device_runs,
    keyed_device,
    member_with_headers,
    new_key_pair,
    oauth_client,
)

pytestmark = pytest.mark.asyncio
FOLDER = "/home/sample/src"


@pytest.fixture(autouse=True)
def _hub():
    device_hub.clear()
    yield
    device_hub.clear()


async def _turn(db, user, device, project, *, folder=FOLDER):
    thread = await chat_session(db, user)
    run = WorkflowRun(project_id=project.id, workflow_kind="phased", workflow_key="sample", title="Sample",
                      status="running", requested_by=user.id)
    db.add(run)
    await db.flush()
    link = WorkflowRunSession(run_id=run.id, session_id=thread.id, role="main", active=True)
    db.add(link)
    job = await start_turn(db, owner_user_id=user.id, device=device, session_id=thread.id, workspace_id=project.id,
                           folder=folder, profile="governed", prompt="Build", permission_mode="acceptEdits")
    job.status, job.turn_state = "running", "accepted"
    await db.commit()
    return SimpleNamespace(thread=thread, run=run, link=link, job=job)


@pytest.fixture
async def case(client, db):
    project = await enable_device_runs(db)
    user, headers = await member_with_headers(client, db, "wip-owner")
    member = UserProject(user_id=user.id, project_id=project.id, role="member")
    db.add(member)
    device, _key, token = await keyed_device(db, user)
    turn = await _turn(db, user, device, project)
    return SimpleNamespace(project=project, user=user, headers=headers, member=member, device=device, token=token,
                           **vars(turn))


async def _ask(client, job_id, token=None, *, headers=None):
    headers = headers or ({"Authorization": f"Bearer {token}"} if token else {})
    return await client.get(f"/api/v1/devices/jobs/{job_id}/wip-permission", headers=headers)


async def _refused(client, case, status, reason):
    response = await _ask(client, case.job.id, case.token)
    assert (response.status_code, response.json()) == (status, {"allowed": False, "reason": reason}), response.text


async def test_the_devices_current_turn_is_allowed_and_nothing_is_written(client, db, case):
    async def counts():
        return [(await db.execute(select(func.count()).select_from(model))).scalar_one()
                for model in (AuditLog, WorkflowRunEvent, DeviceJob)]

    before, version = await counts(), case.run.state_version
    response = await _ask(client, case.job.id, case.token)
    assert response.status_code == 200, response.text
    assert response.json() == {"allowed": True, "workflow_run_id": case.run.id, "turn_id": case.job.turn_id}
    assert response.headers["cache-control"] == "no-store"
    assert await counts() == before
    assert case.run.state_version == version and "wip" not in (case.run.context or {})


async def test_only_the_jobs_device_credential_gets_an_answer(client, db, case):
    _other, _key, other_token = await keyed_device(db, case.user, name="Other")
    _stranger, stranger_headers = await member_with_headers(client, db, "wip-stranger")
    for headers in ({}, {"Authorization": "Bearer nonsense"}, case.headers, stranger_headers,
                    {"Authorization": f"Bearer {other_token}"}):
        response = await _ask(client, case.job.id, headers=headers or {"X-None": "1"})
        assert response.status_code == 404 and case.run.id not in response.text
    assert (await _ask(client, "dj_unknown", case.token)).status_code == 404
    assert (await _ask(client, case.job.id, case.token)).status_code == 200
    job_id = case.job.id
    await revoke_device_grant(db, case.device.grant_id)
    await db.commit()
    db.expire_all()
    assert (await _ask(client, job_id, case.token)).status_code == 404


@pytest.mark.parametrize("change", [
    {"status": "idle", "turn_state": "done"}, {"status": "offered", "turn_state": "sent"},
    {"stop_state": "pending"}, {"stop_state": "sent"}, {"turn_id": None}])
async def test_a_turn_that_is_not_running_or_is_being_stopped_is_refused(client, db, case, change):
    for key, value in change.items():
        setattr(case.job, key, value)
    await db.commit()
    await _refused(client, case, 409, "turn_not_active")


async def test_a_job_the_thread_has_moved_on_from_is_refused(client, db, case):
    from datetime import timedelta

    other, _key, _token = await keyed_device(db, case.user, name="Other")
    db.add(DeviceJob(device_id=other.id, owner_user_id=case.user.id, session_id=case.thread.id,
                     workspace_id=case.project.id, folder=FOLDER, profile="governed", status="running",
                     created_at=case.job.created_at + timedelta(seconds=5)))
    await db.commit()
    await _refused(client, case, 409, "turn_not_active")


@pytest.mark.parametrize("status", ["paused", "stopped", "completed", "failed"])
async def test_a_run_that_does_not_go_on_is_refused(client, db, case, status):
    case.run.status = status
    await db.commit()
    await _refused(client, case, 409, "workflow_run_not_active")


async def test_a_session_unlinked_from_its_run_is_refused(client, db, case):
    case.link.active = False
    await db.commit()
    await _refused(client, case, 409, "workflow_run_not_active")


async def test_an_archived_session_is_refused(client, db, case):
    case.thread.status = "archived"
    await db.commit()
    await _refused(client, case, 409, "session_not_active")


@pytest.mark.parametrize("row", ["job", "thread", "run"])
async def test_a_workspace_mismatch_is_refused(client, db, case, row):
    other = Project(id=str(uuid.uuid4()), name="Elsewhere", is_active=True, config={})
    db.add(other)
    await db.flush()
    setattr(getattr(case, row), "workspace_id" if row == "job" else "project_id", other.id)
    await db.commit()
    await _refused(client, case, 403, "workspace_mismatch")


async def test_an_inactive_workspace_is_refused(client, db, case):
    case.project.is_active = False
    await db.commit()
    await _refused(client, case, 403, "workspace_inactive")


@pytest.mark.parametrize("change", ["left", "viewer", "foreign_run", "foreign_session", "plan", "deactivated"])
async def test_a_person_without_write_rights_is_refused(client, db, case, change):
    other, _headers = await member_with_headers(client, db, "wip-other")
    if change == "left":
        await db.delete(case.member)
    elif change == "viewer":
        case.member.role = "viewer"
    elif change == "foreign_run":
        case.run.requested_by = other.id
    elif change == "foreign_session":
        case.thread.user_id = other.id
    elif change == "plan":
        case.job.turn_permission_mode = "plan"
    else:
        case.user.is_active = False
    await db.commit()
    if change == "foreign_session":
        from app.models import SessionCollaborator

        db.add(SessionCollaborator(session_id=case.thread.id, user_id=case.user.id, role="observer",
                                   invited_by=other.id))
        await db.commit()
    await _refused(client, case, 403, "write_not_permitted")


@pytest.mark.parametrize("change", ["workspace_off", "folder", "profile"])
async def test_a_device_the_policy_no_longer_admits_is_refused(client, db, case, change):
    reason = {"workspace_off": "device_runs_disabled", "folder": "folder_not_allowlisted",
              "profile": "device_profile_unavailable"}[change]
    if change == "workspace_off":
        await enable_device_runs(db, enabled=False)
    elif change == "folder":
        case.device.folders = ["/home/sample/elsewhere"]
    else:
        case.device.profiles = ["seat"]
    await db.commit()
    await _refused(client, case, 403, reason)


@pytest.mark.parametrize("scope", ["workspace", "platform"])
async def test_an_emergency_stop_refuses_until_it_is_lifted(client, db, case, scope):
    state = SafeModeState(project_id=case.project.id if scope == "workspace" else None, state="active", reason="stop")
    db.add(state)
    await db.commit()
    await _refused(client, case, 409, "emergency_stop")
    state.state = "off"
    await db.commit()
    assert (await _ask(client, case.job.id, case.token)).status_code == 200


async def test_another_workspaces_stop_does_not_refuse(client, db, case):
    other = Project(id=str(uuid.uuid4()), name="Elsewhere", is_active=True, config={})
    db.add(other)
    await db.flush()
    db.add(SafeModeState(project_id=other.id, state="active", reason="stop"))
    await db.commit()
    assert (await _ask(client, case.job.id, case.token)).status_code == 200


async def test_a_server_runner_is_allowed_only_while_the_workspace_admits_runners(client, db, case, monkeypatch):
    monkeypatch.setattr(get_settings(), "runner_join_secret", "join-secret-for-tests")
    await oauth_client(db)
    enrolled = await client.post("/api/v1/devices/runner/enroll", json={
        "join_secret": "join-secret-for-tests", "client_id": "octryx-test-client", "name": "runner-a",
        "public_key": new_key_pair()[1], "client_version": "0.0.2", "runtime": ""})
    runner = await db.get(UserDevice, enrolled.json()["device"]["id"])
    grant = await db.get(OAuthGrant, runner.grant_id)
    token, _ = mint_access_token(user_id=runner.owner_user_id, client_id=grant.client_id, grant_id=grant.id,
                                 scopes=list(grant.scopes), resource=DEVICE_AUDIENCE, expires_minutes=15)
    turn = await _turn(db, case.user, runner, case.project, folder="/workspace/abc")
    allowed = await _ask(client, turn.job.id, token)
    assert allowed.status_code == 200, allowed.text
    assert allowed.json()["workflow_run_id"] == turn.run.id
    case.project.config = {**case.project.config, "server_runners": "forbidden"}
    await db.commit()
    refused = await _ask(client, turn.job.id, token)
    assert (refused.status_code, refused.json()["reason"]) == (403, "device_not_assigned")
    assert (await db.get(Session, turn.thread.id)).status == "active"
