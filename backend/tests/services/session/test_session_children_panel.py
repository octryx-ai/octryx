from __future__ import annotations

import uuid

import pytest
from sqlalchemy import select

from app.models import Approval, AuditLog, DeviceJob, Project, Session, SessionCollaborator, UserProject
from app.services.devices.job_events import apply_event
from app.services.devices.runner_pool import SWITCH_FORBIDDEN, WORKSPACE_SWITCH
from app.services.session.children.slots import children_of
from app.services.session.children.spawn import start_children
from app.services.session.children.tasks import ChildTask
from app.services.session_contracts.child_limits import CHILD_TASK_KEY, STATE_CANCELLED, STATE_RUNNING
from tests.devices.device_support import member_with_headers
from tests.devices.test_agent_runtime_pool import _runner
from tests.devices.test_runner_pool import _runners_on  # noqa: F401 - the server runners are on

SETTINGS = "/api/v1/admin/workspaces/{}/children"
TASKS = [ChildTask("Map the order API", "List every order endpoint.", read_only=True),
         ChildTask("Check the tests", "Run the order tests.")]


async def _member(client, db, project_id: str, role: str):
    user, headers = await member_with_headers(client, db, f"children-{role}-{uuid.uuid4().hex[:6]}")
    db.add(UserProject(user_id=user.id, project_id=project_id, role=role))
    await db.commit()
    return user, headers


async def _parent(db, user, project) -> Session:
    parent = Session(user_id=user.id, project_id=project.id, agent_type="diagnosis", origin="device_chat",
                     metadata_={})
    db.add(parent)
    await db.commit()
    return parent


@pytest.mark.asyncio
async def test_a_workspace_admin_sets_the_children_settings_audited(client, db, auth_headers):
    project = (await db.execute(select(Project).where(Project.name == "acme-orders"))).scalar_one()
    body = {"max_parallel": 4, "max_total": 500, "default_budget_usd": 2, "max_budget_usd": 10}

    saved = await client.put(SETTINGS.format(project.id), json=body, headers=auth_headers)

    assert saved.status_code == 200, saved.text
    view = saved.json()
    assert {key: view[key] for key in body} == body and view["defaults"] == {"max_parallel": 3, "max_total": 24}
    audit = (await db.execute(select(AuditLog).where(AuditLog.action == "admin.project_config.updated")
                              .order_by(AuditLog.created_at.desc()).limit(1))).scalar_one()
    assert "children" in str(audit.details)
    cleared = await client.put(SETTINGS.format(project.id), json={}, headers=auth_headers)
    assert cleared.json()["max_parallel"] is None and cleared.json()["max_total"] is None


@pytest.mark.parametrize(("body", "path"), [
    ({"max_parallel": 11}, "max_parallel"),
    ({"max_total": 0}, "max_total"),
    ({"default_budget_usd": "2"}, "default_budget_usd"),
    ({"default_budget_usd": 5, "max_budget_usd": 3}, "default_budget_usd"),
    ({"max_parallel": True}, "max_parallel"),
    ({"max_parallel": 2.5}, "max_parallel"),
    ({"max_total": 10_001}, "max_total"),
    ({"max_budget_usd": 10**400}, "max_budget_usd"),
    ({"default_budget_usd": 1_000_001}, "default_budget_usd"),
])
@pytest.mark.asyncio
async def test_invalid_children_settings_are_refused_with_their_field(client, db, auth_headers, body, path):
    project = (await db.execute(select(Project).where(Project.name == "acme-orders"))).scalar_one()

    refused = await client.put(SETTINGS.format(project.id), json=body, headers=auth_headers)

    assert refused.status_code == 422 and refused.json()["detail"]["path"] == path


@pytest.mark.asyncio
async def test_a_member_cannot_read_or_change_the_children_settings(client, db):
    project = (await db.execute(select(Project).where(Project.name == "acme-orders"))).scalar_one()
    _user, headers = await _member(client, db, project.id, "member")

    assert (await client.get(SETTINGS.format(project.id), headers=headers)).status_code == 403
    assert (await client.put(SETTINGS.format(project.id), json={"max_total": 2}, headers=headers)).status_code == 403


@pytest.mark.asyncio
async def test_a_person_outside_the_workspace_gets_no_children_settings(client, db):
    project = (await db.execute(select(Project).where(Project.name == "acme-orders"))).scalar_one()
    _outsider, headers = await member_with_headers(client, db, f"children-foreign-{uuid.uuid4().hex[:6]}")

    assert (await client.get(SETTINGS.format(project.id), headers=headers)).status_code == 404
    # A write under /api/v1/admin stops at the platform's admin guard first, the same answer for any Workspace.
    refused = await client.put(SETTINGS.format(project.id), json={"max_total": 2}, headers=headers)
    assert (refused.status_code, refused.json()["detail"]) == (403, "Admin role required")


@pytest.mark.asyncio
async def test_saving_the_children_settings_leaves_the_other_workspace_rules_alone(client, db, auth_headers):
    project = (await db.execute(select(Project).where(Project.name == "acme-orders"))).scalar_one()
    project.config = {**(project.config or {}), "glossary_marker": {"kept": True}}
    await db.commit()
    before = {key: value for key, value in project.config.items() if key != "children"}

    saved = await client.put(SETTINGS.format(project.id), json={"max_total": 5}, headers=auth_headers)

    assert saved.status_code == 200, saved.text
    await db.refresh(project)
    assert {key: value for key, value in project.config.items() if key != "children"} == before
    assert project.config["children"] == {"max_total": 5}


@pytest.mark.asyncio
async def test_the_panel_lists_a_threads_children_and_cancels_them(client, db, auth_user, auth_headers):
    _runner_device, project = await _runner(client, db)
    parent = await _parent(db, auth_user, project)
    await start_children(db, parent=parent, user_id=auth_user.id, tasks=TASKS)
    await db.commit()

    listed = await client.get(f"/api/v1/sessions/{parent.id}/children", headers=auth_headers)
    cancelled = await client.post(f"/api/v1/sessions/{parent.id}/children/cancel", json={}, headers=auth_headers)

    rows = listed.json()["children"]
    assert [(row["title"], row["read_only"], row["spent_usd"]) for row in rows] == [
        ("Map the order API", True, "0"), ("Check the tests", False, "0")]
    assert cancelled.status_code == 200, cancelled.text
    assert [child.metadata_[CHILD_TASK_KEY]["state"] for child in await children_of(db, parent.id, fresh=True)] \
        == [STATE_CANCELLED, STATE_CANCELLED]


@pytest.mark.asyncio
async def test_a_person_without_access_to_the_thread_sees_no_panel(client, db, auth_user):
    _runner_device, project = await _runner(client, db)
    parent = await _parent(db, auth_user, project)
    _outsider, headers = await member_with_headers(client, db, f"children-outsider-{uuid.uuid4().hex[:6]}")

    assert (await client.get(f"/api/v1/sessions/{parent.id}/children", headers=headers)).status_code == 404
    assert (await client.post(f"/api/v1/sessions/{parent.id}/children/cancel", json={},
                              headers=headers)).status_code == 404


@pytest.mark.parametrize("session_ids", ["c1", {}, [], None, [""], [1]])
@pytest.mark.asyncio
async def test_a_malformed_cancel_list_cancels_nothing(client, db, auth_user, auth_headers, session_ids):
    _runner_device, project = await _runner(client, db)
    parent = await _parent(db, auth_user, project)
    await start_children(db, parent=parent, user_id=auth_user.id, tasks=TASKS)
    await db.commit()

    refused = await client.post(f"/api/v1/sessions/{parent.id}/children/cancel", json={"session_ids": session_ids},
                                headers=auth_headers)

    assert refused.status_code == 422 and refused.json()["detail"]["reason"] == "session_ids_invalid"
    assert STATE_CANCELLED not in [child.metadata_[CHILD_TASK_KEY]["state"]
                                   for child in await children_of(db, parent.id, fresh=True)]


@pytest.mark.asyncio
async def test_an_observer_of_the_thread_cannot_cancel_its_children(client, db, auth_user):
    _runner_device, project = await _runner(client, db)
    parent = await _parent(db, auth_user, project)
    observer, headers = await member_with_headers(client, db, f"children-observer-{uuid.uuid4().hex[:6]}")
    db.add(SessionCollaborator(session_id=parent.id, user_id=observer.id, role="observer", invited_by=auth_user.id))
    await db.commit()

    assert (await client.get(f"/api/v1/sessions/{parent.id}/children", headers=headers)).status_code == 200
    assert (await client.post(f"/api/v1/sessions/{parent.id}/children/cancel", json={},
                              headers=headers)).status_code == 403


@pytest.mark.asyncio
async def test_a_sibling_started_by_a_contributors_cancel_runs_as_the_threads_owner(client, db, auth_user):
    _runner_device, project = await _runner(client, db)
    project.config = {**(project.config or {}), "children": {"max_parallel": 1}}
    parent = await _parent(db, auth_user, project)
    contributor, headers = await member_with_headers(client, db, f"children-contrib-{uuid.uuid4().hex[:6]}")
    db.add(SessionCollaborator(session_id=parent.id, user_id=contributor.id, role="contributor",
                               invited_by=auth_user.id))
    await start_children(db, parent=parent, user_id=auth_user.id, tasks=TASKS)
    await db.commit()
    waiting, queued = await children_of(db, parent.id)
    db.add(Approval(session_id=waiting.id, requested_by=auth_user.id, action="Approve a write", status="pending"))
    job = (await db.execute(select(DeviceJob).where(DeviceJob.session_id == waiting.id))).scalar_one()
    await apply_event(db, job, "turn_finished", {"turn_id": job.turn_id, "status": "success",
                                                  "result_text": "Waiting."}, limits={})
    await db.commit()

    cancelled = await client.post(f"/api/v1/sessions/{parent.id}/children/cancel",
                                  json={"session_ids": [waiting.id]}, headers=headers)

    assert cancelled.status_code == 200, cancelled.text
    assert [child.metadata_[CHILD_TASK_KEY]["state"] for child in await children_of(db, parent.id, fresh=True)] \
        == [STATE_CANCELLED, STATE_RUNNING]
    started = (await db.execute(select(DeviceJob).where(DeviceJob.session_id == queued.id))).scalar_one()
    assert started.owner_user_id == auth_user.id


@pytest.mark.asyncio
async def test_with_the_server_runners_off_the_start_refusal_says_so(client, db, auth_user):
    _runner_device, project = await _runner(client, db)
    project.config = {**(project.config or {}), WORKSPACE_SWITCH: SWITCH_FORBIDDEN}
    parent = await _parent(db, auth_user, project)

    answer = await start_children(db, parent=parent, user_id=auth_user.id, tasks=TASKS[:1])

    assert answer["reason"] == "server_runners_forbidden"
    assert answer["message"] == "No child session could start: Server runners are off for this Workspace."
