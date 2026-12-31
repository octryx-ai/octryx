"""Who answers for a Workspace: its own active admins and owners, else the active platform admins."""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import select

from app.models import Project, Role, User, UserProject, UserRole
from app.services.authorization.authority import responsible_admin_ids


async def _user(db, *, is_active: bool = True) -> User:
    name = f"responsible-{uuid.uuid4().hex[:8]}"
    user = User(id=str(uuid.uuid4()), username=name, email=f"{name}@example.com", password_hash="x",
                display_name=name, is_active=is_active)
    db.add(user)
    await db.flush()
    return user


async def _platform_admin(db, *, is_active: bool = True) -> User:
    user = await _user(db, is_active=is_active)
    role = (await db.execute(select(Role).where(Role.name == "admin"))).scalar_one()
    db.add(UserRole(user_id=user.id, role_id=role.id))
    await db.flush()
    return user


async def _workspace(db, *members: tuple[User, str]) -> Project:
    project = Project(name=f"responsible-{uuid.uuid4().hex[:8]}", description="", is_active=True)
    db.add(project)
    await db.flush()
    db.add_all(UserProject(user_id=user.id, project_id=project.id, role=role) for user, role in members)
    await db.flush()
    return project


@pytest.mark.asyncio
async def test_the_active_admins_and_owners_of_the_workspace_answer_for_it(db):
    admin, owner, member = await _user(db), await _user(db), await _user(db)
    inactive, elsewhere = await _user(db, is_active=False), await _user(db)
    workspace = await _workspace(db, (admin, "admin"), (owner, "owner"), (member, "member"), (inactive, "owner"))
    await _workspace(db, (elsewhere, "admin"))

    assert await responsible_admin_ids(db, workspace.id) == sorted([admin.id, owner.id])


@pytest.mark.asyncio
async def test_without_an_active_workspace_admin_the_active_platform_admins_answer(db):
    platform_admin, inactive_platform_admin = await _platform_admin(db), await _platform_admin(db, is_active=False)
    member, inactive_owner = await _user(db), await _user(db, is_active=False)
    workspace = await _workspace(db, (member, "member"), (inactive_owner, "owner"))

    responsible = await responsible_admin_ids(db, workspace.id)

    assert platform_admin.id in responsible
    assert not {inactive_platform_admin.id, member.id, inactive_owner.id} & set(responsible)
    assert responsible == sorted(set(responsible))


@pytest.mark.asyncio
@pytest.mark.parametrize("workspace_id", [None, "", "unknown-workspace"])
async def test_without_a_known_workspace_the_platform_admins_answer(db, workspace_id):
    platform_admin, workspace_admin = await _platform_admin(db), await _user(db)
    await _workspace(db, (workspace_admin, "admin"))

    responsible = await responsible_admin_ids(db, workspace_id)

    assert platform_admin.id in responsible
    assert workspace_admin.id not in responsible


@pytest.mark.asyncio
async def test_nobody_answers_when_no_active_admin_is_left(db):
    for user in (await db.execute(select(User))).scalars():
        user.is_active = False
    await db.flush()

    assert await responsible_admin_ids(db, None) == []
