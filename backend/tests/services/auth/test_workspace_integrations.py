from __future__ import annotations

import uuid
from datetime import datetime

import pytest
from fastapi import HTTPException
from sqlalchemy import select

from app.models import AuditLog, ProjectUserRoleAssignment, User, UserProject
from app.services.project.private_workspace import ensure_private_workspace
from tests.devices.device_support import user_named
from tests.knowledge_evidence_seed_support import seed_workspace
from tests.policy_engine_support import bearer

pytestmark = pytest.mark.asyncio


def _base(workspace_id: str) -> str:
    return f"/api/v1/workspaces/{workspace_id}/integrations"


async def _integration(client, auth_headers, workspace_id: str, scopes: list[str]) -> tuple[dict, str]:
    created = await client.post(_base(workspace_id), json={"name": "Order portal", "scopes": scopes},
                                headers=auth_headers)
    assert created.status_code == 201, created.text
    integration = created.json()
    key = await client.post(f"{_base(workspace_id)}/{integration['id']}/keys", json={"name": "production"},
                            headers=auth_headers)
    assert key.status_code == 201, key.text
    return integration, key.json()["api_key"]


async def test_an_integration_is_its_own_member_of_one_workspace(client, auth_headers, db):
    workspace_id = await seed_workspace(db)
    await seed_workspace(db)
    await db.commit()
    integration, raw = await _integration(client, auth_headers, workspace_id, ["project:read", "sessions:read"])

    principal = await db.get(User, integration["principal_user_id"])
    assert principal.account_type == "integration" and principal.display_name == "Order portal (integration)"
    memberships = (await db.execute(select(UserProject.project_id, UserProject.role)
                                    .where(UserProject.user_id == principal.id))).all()
    assert [tuple(row) for row in memberships] == [(workspace_id, "member")]
    assert (await db.execute(select(ProjectUserRoleAssignment.project_id)
                             .where(ProjectUserRoleAssignment.user_id == principal.id))).scalars().all() == [workspace_id]

    whoami = await client.get("/api/v1/auth/whoami", headers={"X-API-Key": raw})
    assert whoami.status_code == 200 and whoami.json()["id"] == principal.id
    projects = await client.get("/api/v1/projects", headers={"X-API-Key": raw})
    assert projects.status_code == 200, projects.text
    assert [item["id"] for item in projects.json()] == [workspace_id]

    actions = (await db.execute(select(AuditLog.action).where(AuditLog.resource_id == integration["id"])
                                .order_by(AuditLog.created_at))).scalars().all()
    assert actions == ["workspace_integration.created", "workspace_integration.key_issued"]


async def test_the_listing_shows_the_integration_and_its_keys_without_secrets(client, auth_headers, db):
    workspace_id = await seed_workspace(db)
    await db.commit()
    integration, raw = await _integration(client, auth_headers, workspace_id, ["sessions:read"])
    listing = await client.get(_base(workspace_id), headers=auth_headers)
    assert listing.status_code == 200
    [item] = listing.json()["items"]
    assert item["id"] == integration["id"] and item["scopes"] == ["sessions:read"]
    assert [key["name"] for key in item["keys"]] == ["production"]
    assert raw not in listing.text
    assert "admin" not in listing.json()["scopes"] and "sessions:write" in listing.json()["scopes"]


async def test_a_private_workspace_has_no_integrations(client, auth_headers, db):
    admin = (await db.execute(select(User).where(User.username == "admin"))).scalar_one()
    private = await ensure_private_workspace(db, admin)
    await db.commit()
    response = await client.post(_base(private.id), json={"name": "Portal"}, headers=auth_headers)
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "private_workspace"


async def test_only_a_workspace_admin_manages_integrations(client, auth_headers, db):
    workspace_id = await seed_workspace(db)
    member = await user_named(db, f"member-{uuid.uuid4().hex[:6]}")
    db.add(UserProject(user_id=member.id, project_id=workspace_id, role="member"))
    db.add(ProjectUserRoleAssignment(user_id=member.id, project_id=workspace_id, role_name="member"))
    outsider = await user_named(db, f"outsider-{uuid.uuid4().hex[:6]}")
    await db.commit()
    assert (await client.post(_base(workspace_id), json={"name": "Portal"}, headers=bearer(member.id))).status_code == 403
    assert (await client.get(_base(workspace_id), headers=bearer(outsider.id))).status_code == 404


async def test_an_integration_never_holds_admin_or_key_scopes(client, auth_headers, db):
    workspace_id = await seed_workspace(db)
    await db.commit()
    for scope in ("admin", "api_keys:write", "model:invoke"):
        response = await client.post(_base(workspace_id), json={"name": "Portal", "scopes": [scope]},
                                     headers=auth_headers)
        assert response.status_code == 422 and response.json()["detail"]["code"] == "scope_not_allowed", scope


async def test_a_revoked_key_and_a_deleted_integration_fail_at_once(client, auth_headers, db):
    workspace_id = await seed_workspace(db)
    await db.commit()
    integration, raw = await _integration(client, auth_headers, workspace_id, ["sessions:read"])
    second = (await client.post(f"{_base(workspace_id)}/{integration['id']}/keys", json={"name": "staging"},
                                headers=auth_headers)).json()
    first_id = next(key["id"] for key in (await client.get(_base(workspace_id), headers=auth_headers)).json()[
        "items"][0]["keys"] if key["name"] == "production")

    revoked = await client.delete(f"{_base(workspace_id)}/{integration['id']}/keys/{first_id}", headers=auth_headers)
    assert revoked.status_code == 200 and revoked.json()["revoked_at"]
    assert (await client.get("/api/v1/sessions", headers={"X-API-Key": raw})).status_code == 401
    assert (await client.get("/api/v1/sessions", headers={"X-API-Key": second["api_key"]})).status_code == 200

    deleted = await client.delete(f"{_base(workspace_id)}/{integration['id']}", headers=auth_headers)
    assert deleted.status_code == 200 and deleted.json()["deleted"] is True
    assert (await client.get("/api/v1/sessions", headers={"X-API-Key": second["api_key"]})).status_code == 401
    assert (await client.get(_base(workspace_id), headers=auth_headers)).json()["items"] == []


async def test_a_rotation_replaces_the_key(client, auth_headers, db):
    workspace_id = await seed_workspace(db)
    await db.commit()
    integration, raw = await _integration(client, auth_headers, workspace_id, ["sessions:read"])
    key_id = (await client.get(_base(workspace_id), headers=auth_headers)).json()["items"][0]["keys"][0]["id"]
    rotated = await client.post(f"{_base(workspace_id)}/{integration['id']}/keys/{key_id}/rotate",
                                headers=auth_headers)
    assert rotated.status_code == 201
    assert rotated.json()["name"] == "production" and rotated.json()["id"] != key_id
    assert (await client.get("/api/v1/sessions", headers={"X-API-Key": raw})).status_code == 401
    assert (await client.get("/api/v1/sessions", headers={"X-API-Key": rotated.json()["api_key"]})).status_code == 200


async def test_narrowing_the_integration_narrows_its_keys(client, auth_headers, db):
    workspace_id = await seed_workspace(db)
    await db.commit()
    integration, raw = await _integration(client, auth_headers, workspace_id, ["sessions:read", "project:read"])
    narrowed = await client.patch(f"{_base(workspace_id)}/{integration['id']}", json={"scopes": ["project:read"]},
                                  headers=auth_headers)
    assert narrowed.status_code == 200 and narrowed.json()["keys"][0]["scopes"] == ["project:read"]
    refused = await client.get("/api/v1/sessions", headers={"X-API-Key": raw})
    assert refused.status_code == 403 and refused.json()["detail"]["required_scope"] == "sessions:read"


async def test_an_integration_key_cannot_manage_integrations(client, auth_headers, db):
    workspace_id = await seed_workspace(db)
    await db.commit()
    _integration_row, raw = await _integration(client, auth_headers, workspace_id, ["read", "write"])
    response = await client.post(_base(workspace_id), json={"name": "Minted"}, headers={"X-API-Key": raw})
    assert response.status_code == 403 and response.json()["detail"]["code"] == "scope_missing"


async def test_every_read_as_an_integration_stays_in_its_workspace(client, auth_headers, db):
    from app.models import Session
    from app.services.data_access import Viewer, reading_as

    workspace_id, other = await seed_workspace(db), await seed_workspace(db)
    await db.commit()
    integration, _raw = await _integration(client, auth_headers, workspace_id, ["sessions:read"])
    principal = integration["principal_user_id"]
    here = Session(id=str(uuid.uuid4()), user_id=principal, project_id=workspace_id, origin="chat")
    # A row of the principal outside its Workspace, as a run it started could write: still out of its reach.
    elsewhere = Session(id=str(uuid.uuid4()), user_id=principal, project_id=other, origin="chat")
    db.add_all([here, elsewhere])
    await db.commit()
    with reading_as(Viewer(principal)):
        visible = (await db.execute(select(Session.id).where(Session.user_id == principal)
                                    .execution_options(populate_existing=True))).scalars().all()
    assert visible == [here.id]


async def test_an_integration_is_a_member_of_its_own_workspace_only(client, auth_headers, db):
    from app.services.admin.governance.admin_identity_group_service import create_group
    from app.services.admin.governance.admin_user_service import update_user

    workspace_id, other = await seed_workspace(db), await seed_workspace(db)
    await db.commit()
    integration, raw = await _integration(client, auth_headers, workspace_id, ["sessions:read"])
    principal = integration["principal_user_id"]
    foreign = await client.put(f"/admin/chat/api/panel/projects/{other}/access", headers=auth_headers,
                               json={"assignments": [{"user_id": principal, "project_role": "member"}]})
    assert foreign.status_code == 409 and foreign.json()["detail"]["code"] == "integration_principal"
    group = await create_group(db, payload={"name": f"group-{uuid.uuid4().hex[:6]}"})
    with pytest.raises(HTTPException) as refused:
        await update_user(db, admin_id="admin", user_id=principal, payload={"group_ids": [group["id"]]})
    assert refused.value.status_code == 409
    await db.rollback()
    # Saving its own Workspace's member list without it keeps it: it is a member through its integration.
    own = await client.put(f"/admin/chat/api/panel/projects/{workspace_id}/access", headers=auth_headers,
                           json={"assignments": []})
    assert own.status_code == 200, own.text
    assert (await client.get("/api/v1/sessions", headers={"X-API-Key": raw})).status_code == 200


async def test_deleting_an_integration_stops_what_it_owns_and_ends_its_memberships(client, auth_headers, db):
    from app.models import Task

    workspace_id = await seed_workspace(db)
    await db.commit()
    integration, _raw = await _integration(client, auth_headers, workspace_id, ["sessions:read"])
    principal = integration["principal_user_id"]
    task = Task(id=str(uuid.uuid4()), project_id=workspace_id, name="Nightly", task_type="agent_run", config={},
                dispatch_binding="task_definition", owner_id=principal, is_active=True)
    db.add(task)
    await db.commit()
    task_id = task.id
    assert (await client.delete(f"{_base(workspace_id)}/{integration['id']}", headers=auth_headers)).status_code == 200
    db.expire_all()
    assert (await db.get(Task, task_id)).is_active is False
    assert (await db.execute(select(UserProject).where(UserProject.user_id == principal))).all() == []


async def test_a_key_cannot_expire_in_the_past_and_a_rotation_drops_a_passed_expiry(client, auth_headers, db):
    from app.models import APIKey

    workspace_id = await seed_workspace(db)
    await db.commit()
    integration, _raw = await _integration(client, auth_headers, workspace_id, ["sessions:read"])
    past = await client.post(f"{_base(workspace_id)}/{integration['id']}/keys",
                             json={"name": "old", "expires_at": "2020-01-01T00:00:00Z"}, headers=auth_headers)
    assert past.status_code == 422 and past.json()["detail"]["code"] == "expiry_in_the_past"
    key_id = (await client.get(_base(workspace_id), headers=auth_headers)).json()["items"][0]["keys"][0]["id"]
    key = await db.get(APIKey, key_id)
    key.expires_at = datetime(2020, 1, 1)
    await db.commit()
    rotated = await client.post(f"{_base(workspace_id)}/{integration['id']}/keys/{key_id}/rotate",
                                headers=auth_headers)
    assert rotated.status_code == 201 and rotated.json()["expires_at"] is None


async def test_an_integration_is_offered_only_scopes_some_route_accepts(client, auth_headers, db):
    workspace_id = await seed_workspace(db)
    await db.commit()
    offered = (await client.get(_base(workspace_id), headers=auth_headers)).json()["scopes"]
    assert {"tools:read", "session:read", "database:read", "mcp:knowledge:read", "model:invoke"}.isdisjoint(offered)
    refused = await client.post(_base(workspace_id), json={"name": "Portal", "scopes": ["tools:read"]},
                                headers=auth_headers)
    assert refused.status_code == 422
