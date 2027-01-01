"""Who counts as a platform admin, apart from the admin of one Workspace."""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import select

from app.models import Permission, Project, Role, User, UserProject, UserRole
from app.services.admin.governance import admin_access_service
from app.services.authorization import authority as admin_authority
from app.services.authorization.authority import (
    ADMIN_PANEL_PERMISSIONS,
    PROJECT_ADMIN_ROLES,
    has_permission,
    holds_platform_admin_access,
    is_global_admin,
)


async def _user(db, *, role: Role | None = None, is_active: bool = True) -> User:
    name = f"authority-{uuid.uuid4().hex[:8]}"
    user = User(id=str(uuid.uuid4()), username=name, email=f"{name}@example.com", password_hash="x",
                display_name=name, is_active=is_active)
    db.add(user)
    await db.flush()
    if role is not None:
        db.add(UserRole(user_id=user.id, role_id=role.id))
        await db.flush()
    return user


async def _role(db, name: str, *permissions: tuple[str, str]) -> Role:
    role = Role(name=name)
    db.add(role)
    await db.flush()
    db.add_all(Permission(role_id=role.id, resource=resource, action=action) for resource, action in permissions)
    await db.flush()
    return role


@pytest.mark.asyncio
async def test_only_the_exact_admin_role_is_global_admin(db):
    admin_role = (await db.execute(select(Role).where(Role.name == "admin"))).scalar_one()
    admin = await _user(db, role=admin_role)
    lookalike = await _user(db, role=await _role(db, "superadmin"))

    assert await is_global_admin(db, admin.id)
    assert await holds_platform_admin_access(db, admin.id)
    assert not await is_global_admin(db, lookalike.id)
    assert not await holds_platform_admin_access(db, lookalike.id)


@pytest.mark.asyncio
async def test_a_panel_permission_grants_platform_access_but_not_global_admin(db):
    auditor = await _user(db, role=await _role(db, "authority-auditor", ("audit", "read")))
    reader = await _user(db, role=await _role(db, "authority-reader", ("knowledge", "read")))

    assert ("audit", "read") in ADMIN_PANEL_PERMISSIONS
    assert await holds_platform_admin_access(db, auditor.id)
    assert not await is_global_admin(db, auditor.id)
    assert not await holds_platform_admin_access(db, reader.id)


@pytest.mark.asyncio
async def test_permission_needs_the_exact_grant_and_an_active_account(db):
    role = await _role(db, "authority-users", ("users", "read"))
    active = await _user(db, role=role)
    inactive = await _user(db, role=role, is_active=False)

    assert await has_permission(db, active.id, resource="users", action="read")
    assert not await has_permission(db, active.id, resource="users", action="write")
    assert not await has_permission(db, inactive.id, resource="users", action="read")
    assert not await has_permission(db, "unknown-user", resource="users", action="read")


@pytest.mark.asyncio
@pytest.mark.parametrize(("workspace_role", "capable"), [("admin", True), ("owner", True), ("member", False)])
async def test_a_workspace_role_never_grants_platform_authority(db, workspace_role, capable):
    user = await _user(db)
    project = Project(name=f"authority-{uuid.uuid4().hex[:8]}", description="", is_active=True)
    db.add(project)
    await db.flush()
    db.add(UserProject(user_id=user.id, project_id=project.id, role=workspace_role))
    await db.flush()

    assert (workspace_role in PROJECT_ADMIN_ROLES) is capable
    assert not await is_global_admin(db, user.id)
    assert not await holds_platform_admin_access(db, user.id)
    assert await admin_access_service.is_admin_capable(db, user.id) is capable


def test_the_admin_service_serves_the_same_contract():
    for name in set(admin_authority.__all__) - {"responsible_admin_ids"}:
        assert name in admin_access_service.__all__
        assert getattr(admin_access_service, name) is getattr(admin_authority, name)
