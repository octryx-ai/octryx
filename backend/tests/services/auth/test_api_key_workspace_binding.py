from __future__ import annotations

import re
import uuid

import pytest
from sqlalchemy import select

from app.main import app
from app.models import Session, User
from app.services.data_access import Viewer, reading_as
from tests.knowledge_evidence_seed_support import seed_workspace
from tests.services.auth.api_key_support import filled, key_headers, key_routes, request_unlimited

pytestmark = pytest.mark.asyncio

WORKSPACE_PARAMS = ("project_id", "workspace_id", "projectId", "workspaceId")


def _names_workspace(path: str) -> bool:
    return any(f"{{{name}}}" in path for name in WORKSPACE_PARAMS)


async def _two_workspaces(db) -> tuple[User, str, str, str]:
    admin = (await db.execute(select(User).where(User.username == "admin"))).scalar_one()
    bound, other = await seed_workspace(db), await seed_workspace(db)
    session = Session(id=str(uuid.uuid4()), user_id=admin.id, project_id=other, origin="chat")
    db.add(session)
    await db.commit()
    return admin, bound, other, session.id


async def test_a_bound_key_cannot_reach_another_workspace_by_name(client, db):
    admin, bound, other, _session = await _two_workspaces(db)
    headers = await key_headers(db, admin.id, ["admin"], project_id=bound)
    reached = []
    for route in key_routes(app):
        if not route.path.startswith("/api/v1/") or not _names_workspace(route.path):
            continue
        for method in sorted(route.methods - {"HEAD"}):
            path = filled(route.path, dict.fromkeys(WORKSPACE_PARAMS, other))
            response = await request_unlimited(client, method, path, json={}, headers=headers)
            if response.status_code < 300:
                reached.append((method, route.path, response.status_code))
    assert reached == []


async def test_a_bound_key_lists_nothing_of_another_workspace(client, db):
    admin, bound, other, session_id = await _two_workspaces(db)
    unbound = await key_headers(db, admin.id, ["admin"])
    assert session_id in (await client.get("/api/v1/sessions", headers=unbound)).text
    headers = await key_headers(db, admin.id, ["admin"], project_id=bound)
    leaked = []
    for route in key_routes(app):
        if not route.path.startswith("/api/v1/") or "{" in route.path or "GET" not in route.methods:
            continue
        response = await request_unlimited(client, "GET", route.path, headers=headers)
        if response.status_code < 300 and re.search(f"{other}|{session_id}", response.text):
            leaked.append(route.path)
    assert leaked == []


async def test_a_bound_key_cannot_start_a_session_in_another_workspace(client, db):
    admin, bound, other, session_id = await _two_workspaces(db)
    headers = await key_headers(db, admin.id, ["admin"], project_id=bound)
    response = await client.post("/api/v1/sessions", json={"project_id": other}, headers=headers)
    assert response.status_code >= 400
    created = (await db.execute(select(Session.id).where(Session.project_id == other))).scalars().all()
    assert created == [session_id]


async def test_a_bound_viewer_reads_only_its_workspace(db):
    admin, bound, other, session_id = await _two_workspaces(db)
    with reading_as(Viewer(admin.id, workspace_id=bound)):
        assert await db.get(Session, session_id, populate_existing=True) is None
    with reading_as(Viewer(admin.id, workspace_id=other)):
        assert (await db.get(Session, session_id, populate_existing=True)).project_id == other


async def test_a_platform_admins_bound_key_writes_nothing_into_a_workspace_a_body_names(client, db):
    from app.models import Task

    admin, bound, other, _session = await _two_workspaces(db)
    headers = await key_headers(db, admin.id, ["admin"], project_id=bound)
    body = {"workspace_id": other, "name": "Team daily", "template": "daily_brief",
            "params": {"sources": [{"step": "yesterday", "source": "octryx"}]}}
    refused = await client.post("/api/v1/team-flows", json=body, headers=headers)
    assert refused.status_code == 404, refused.text  # like a Workspace that does not exist
    assert (await db.execute(select(Task.id).where(Task.project_id == other))).scalars().all() == []
    unbound = await key_headers(db, admin.id, ["admin"])
    assert (await client.post("/api/v1/team-flows", json=body, headers=unbound)).status_code != 404


async def test_the_role_lookup_holds_a_bound_caller_to_its_workspace_and_no_one_else(db, monkeypatch):
    from app.services.access_control import get_project_role_for_user
    from app.services.workspace_access import private_workspace

    admin, bound, other, _session = await _two_workspaces(db)
    looked_up: list[str] = []
    real = private_workspace.private_project

    async def recorded(session, project_id):
        looked_up.append(project_id)
        return await real(session, project_id)

    monkeypatch.setattr(private_workspace, "private_project", recorded)
    someone = (await db.execute(select(User.id).where(User.id != admin.id))).scalars().first()
    with reading_as(Viewer(admin.id, workspace_id=bound)):
        assert await get_project_role_for_user(db, admin.id, other) is None
        assert looked_up == []  # refused by the binding itself, before any lookup
        assert await get_project_role_for_user(db, admin.id, bound) == "admin"
        # Another person under this caller's binding is looked up as always, never refused by it.
        await get_project_role_for_user(db, someone, other)
        assert looked_up == [bound, other]
    with reading_as(Viewer(admin.id)):
        assert await get_project_role_for_user(db, admin.id, other) == "admin"
    assert await get_project_role_for_user(db, admin.id, other) == "admin"  # no viewer at all
