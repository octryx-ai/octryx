"""Who has which role in a Workspace, through the public gates: direct, group and role grants, private Workspaces, agents
and API keys."""

from __future__ import annotations

import uuid

import pytest
from fastapi import HTTPException
from sqlalchemy import select

from app.models import (
    AgentDefinition,
    IdentityGroup,
    Project,
    ProjectGroup,
    ProjectGroupRoleAssignment,
    ProjectUserRoleAssignment,
    Role,
    User,
    UserGroup,
    UserProject,
    UserRole,
)
from app.services.access_control import get_project_role_for_user, require_project_access, require_project_scope
from app.services.agent_visibility import agent_access, editable_agent_clause, visible_agent_clause
from app.services.api_key.service import create_api_key_for_user
from app.services.data_access import Viewer, reading_as
from app.services.project import get_project_access_details, get_user_project_ids
from app.services.project.private_workspace import ensure_private_workspace
from app.services.workspace_access import private_workspace
from tests.devices.device_support import user_named

pytestmark = pytest.mark.asyncio


async def _person(db, platform_role: str | None = None) -> User:
    person = await user_named(db, f"rights-{uuid.uuid4().hex[:8]}")
    if platform_role:
        role = (await db.execute(select(Role).where(Role.name == platform_role))).scalar_one()
        db.add(UserRole(user_id=person.id, role_id=role.id))
        await db.flush()
    return person


async def _workspace(db, name: str, **fields) -> Project:
    project = Project(id=str(uuid.uuid4()), name=f"{name}-{uuid.uuid4().hex[:6]}", **{"config": {}, **fields})
    db.add(project)
    await db.flush()
    return project


async def _group_grant(db, person: User, project: Project, name: str, *, roles=(), role="member", active=True) -> str:
    group = IdentityGroup(name=f"{name}-{uuid.uuid4().hex[:6]}", is_active=active)
    db.add(group)
    await db.flush()
    db.add_all([UserGroup(user_id=person.id, group_id=group.id),
                ProjectGroup(project_id=project.id, group_id=group.id, role=role)])
    await db.flush()
    db.add_all([ProjectGroupRoleAssignment(group_id=group.id, project_id=project.id, role_name=item)
                for item in roles])
    await db.flush()
    return group.name


async def _details(db, person: User) -> dict[str, dict]:
    return {item["id"]: item for item in await get_project_access_details(person.id, db)}


def _role_rule(role: str, *project_roles: str) -> dict:
    return {"role_access_assignments": [{"role": role, "project_roles": list(project_roles)}]}


async def test_direct_group_and_role_grants_merge_into_one_entry(db):
    person = await _person(db, "viewer")
    project = await _workspace(db, "merged", config=_role_rule("Viewer", "auditor", "reviewer"))
    db.add(UserProject(user_id=person.id, project_id=project.id, role="member"))
    await db.flush()
    db.add_all([ProjectUserRoleAssignment(user_id=person.id, project_id=project.id, role_name=name)
                for name in ("reader", "author")])
    group = await _group_grant(db, person, project, "team", roles=("reviewer",))

    assert (await _details(db, person))[project.id] == {
        "id": project.id, "name": project.name, "role": "author",
        "project_roles": ["author", "reader", "reviewer", "auditor"], "source": "direct,group,role", "group": group}
    assert await get_project_role_for_user(db, person.id, project.id) == "author"


async def test_each_grant_alone_gives_its_own_role_and_source(db):
    person = await _person(db, "viewer")
    direct, grouped, ruled = [await _workspace(db, name) for name in ("a-direct", "b-group", "c-role")]
    ruled.config = _role_rule("viewer", "Reviewer", "reviewer", "")
    db.add(UserProject(user_id=person.id, project_id=direct.id, role="owner"))
    group = await _group_grant(db, person, grouped, "team", role="author")

    access = await _details(db, person)
    expected = {direct.id: (["owner"], "direct"), grouped.id: (["author"], "group"), ruled.id: (["reviewer"], "role")}
    assert {key: (access[key]["project_roles"], access[key]["source"]) for key in expected} == expected
    assert access[grouped.id]["group"] == group
    listed = [item for item in await get_user_project_ids(person.id, db) if item in expected]
    assert listed == [direct.id, grouped.id, ruled.id]  # by name


async def test_two_groups_name_both_and_keep_the_first_role(db):
    person = await _person(db)
    project = await _workspace(db, "two-groups")
    first = await _group_grant(db, person, project, "alpha", roles=("reader",))
    second = await _group_grant(db, person, project, "beta", roles=("owner",))

    entry = (await _details(db, person))[project.id]
    assert (entry["role"], entry["project_roles"]) == ("reader", ["reader", "owner"])
    assert entry["group"] == f"{first}, {second}"


async def test_grants_that_no_longer_hold_give_nothing(db):
    person = await _person(db, "viewer")
    inactive, archived, foreign_rule, broken = [
        await _workspace(db, name, **fields) for name, fields in (
            ("inactive-group", {}), ("archived", {"is_active": False, "config": _role_rule("viewer", "owner")}),
            ("other-role", {"config": _role_rule("developer", "owner")}),
            ("broken-rule", {"config": {"role_access_assignments": ["viewer", {"project_roles": ["owner"]}]}}))]
    await _group_grant(db, person, inactive, "gone", roles=("owner",), active=False)
    await _group_grant(db, person, archived, "team", roles=("owner",))

    assert not {inactive.id, archived.id, foreign_rule.id, broken.id} & set(await _details(db, person))
    for project in (inactive, archived, foreign_rule, broken):
        with pytest.raises(HTTPException) as refused:
            await require_project_access(db, person.id, project.id)
        assert refused.value.status_code == 404


async def test_no_grant_opens_someone_elses_private_workspace(db):
    owner, intruder = await _person(db), await _person(db, "admin")
    private = await ensure_private_workspace(db, owner)
    private.config = {**private.config, **_role_rule("admin", "owner")}
    db.add(UserProject(user_id=intruder.id, project_id=private.id, role="owner"))
    await _group_grant(db, intruder, private, "team", roles=("owner",))

    assert private.id not in await _details(db, intruder)
    assert await get_project_role_for_user(db, intruder.id, private.id) is None
    with pytest.raises(HTTPException) as refused:
        await require_project_scope(db, intruder.id, private.id)
    assert refused.value.status_code == 404
    own = (await _details(db, owner))[private.id]
    assert (own["role"], own["project_roles"], own["private"]) == ("owner", ["owner"], True)


async def test_agents_follow_the_workspace_roles_and_private_ones_stay_hidden_from_admins(db):
    owner, member, admin = await _person(db), await _person(db), await _person(db, "admin")
    shared, edited, private = (await _workspace(db, "shared"), await _workspace(db, "edited"),
                               await ensure_private_workspace(db, owner))
    db.add_all([UserProject(user_id=member.id, project_id=shared.id, role="member"),
                UserProject(user_id=member.id, project_id=edited.id, role="owner")])
    agents = {project.id: AgentDefinition(owner_id=owner.id, project_id=project.id, name="agent")
              for project in (shared, edited, private)}
    db.add_all(agents.values())
    await db.flush()

    async def workspaces(clause) -> set[str]:
        ids = [agent.id for agent in agents.values()]
        rows = await db.execute(select(AgentDefinition.project_id).where(AgentDefinition.id.in_(ids), clause))
        return set(rows.scalars())

    assert await workspaces(await visible_agent_clause(db, member.id)) == {shared.id, edited.id}
    assert await workspaces(await editable_agent_clause(db, member.id)) == {edited.id}
    assert await workspaces(await visible_agent_clause(db, admin.id)) == {shared.id, edited.id}
    assert not (await agent_access(db, admin.id)).can_edit(agents[private.id])
    assert await workspaces(await visible_agent_clause(db, owner.id)) == {shared.id, edited.id, private.id}


async def test_a_bound_caller_is_refused_elsewhere_before_any_lookup_and_nobody_else_is(db, monkeypatch):
    admin, member = await _person(db, "admin"), await _person(db)
    bound, other = await _workspace(db, "bound"), await _workspace(db, "other")
    db.add(UserProject(user_id=member.id, project_id=other.id, role="reader"))
    await db.flush()
    looked_up: list[str] = []
    real = private_workspace.private_project

    async def recorded(session, project_id):
        looked_up.append(project_id)
        return await real(session, project_id)

    monkeypatch.setattr(private_workspace, "private_project", recorded)
    with reading_as(Viewer(admin.id, workspace_id=bound.id)):
        assert await get_project_role_for_user(db, admin.id, other.id) is None
        assert looked_up == []
        assert await get_project_role_for_user(db, admin.id, bound.id) == "admin"
        await get_project_role_for_user(db, member.id, other.id)
    assert looked_up == [bound.id, other.id]
    assert await get_project_role_for_user(db, member.id, other.id) == "reader"


async def test_a_deactivated_person_loses_the_role_and_the_denial_names_nobody(db, caplog):
    person, project = await _person(db), await _workspace(db, "left")
    db.add(UserProject(user_id=person.id, project_id=project.id, role="owner"))
    person.is_active = False
    await db.flush()

    with caplog.at_level("INFO"):
        assert await get_project_role_for_user(db, person.id, project.id) is None
    assert "action=workspace.read reason=inactive_identity" in caplog.text
    assert person.id not in caplog.text and project.id not in caplog.text


async def test_an_api_key_cannot_be_bound_to_a_workspace_its_creator_does_not_see(db):
    owner = await _person(db)
    admin = await _person(db, "admin")
    private, shared = await ensure_private_workspace(db, owner), await _workspace(db, "shared")

    with pytest.raises(HTTPException) as refused:
        await create_api_key_for_user(db, current_user=admin, name="k", project_id=private.id, scopes=["admin"])
    assert refused.value.status_code == 404
    key, _raw = await create_api_key_for_user(db, current_user=admin, name="k", project_id=shared.id, scopes=["admin"])
    assert key.project_id == shared.id
