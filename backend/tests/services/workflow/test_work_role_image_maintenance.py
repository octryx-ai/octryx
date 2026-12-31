"""The image principal, inactive by design, edits roles only inside the upgrade of one Workspace; nobody else inherits
that exception, whatever admin role an inactive account still holds."""
from __future__ import annotations

import uuid
from typing import Any

import pytest
from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Project, Role, User, UserProject, UserRole
from app.models.runtime.work_role_model import WorkRole, WorkRoleAuditEvent
from app.services.plugins.image import service_user
from app.services.work_role_model.admin_catalog import delete_role, set_trusted, update_role
from app.services.work_role_model.errors import WorkRoleError
from app.services.work_role_model.image_scope import _SCOPE, ACCOUNT_TYPE, SERVICE_USERNAME, image_role_update

pytestmark = pytest.mark.asyncio
FORBIDDEN, NOT_FOUND = (403, "forbidden"), (404, "role_not_found")


async def _role(db: AsyncSession, *, shared: bool = False) -> WorkRole:
    workspace = Project(id=str(uuid.uuid4()), name=f"ws-{uuid.uuid4()}", is_active=True, config={})
    db.add(workspace)
    await db.flush()
    scope = {} if shared else {"project_id": workspace.id, "scope_key": workspace.id}
    role = WorkRole(key=f"r{uuid.uuid4().hex[:12]}", name="Before", **scope)
    db.add(role)
    await db.flush()
    return role


async def _account(db: AsyncSession, *, admin: bool = True, **fields: Any) -> User:
    name = f"user-{uuid.uuid4()}"
    user = User(id=str(uuid.uuid4()), **{"username": name, "email": f"{name}@example.com", "password_hash": "x",
                                         "is_active": False, **fields})
    db.add(user)
    await db.flush()
    if admin:
        db.add(UserRole(user_id=user.id, role_id=await db.scalar(select(Role.id).where(Role.name == "admin"))))
        await db.flush()
    return user


async def _edit(db: AsyncSession, user: User, role_id: str, operation: str = "update") -> Any:
    try:
        if operation == "trust":
            await set_trusted(db, user, role_id, {"trusted": True, "reason": "test", "expected_version": 1})
        elif operation == "delete":
            await delete_role(db, user, role_id)
        else:
            await update_role(db, user, role_id, {"name": "After", "expected_version": 1})
    except WorkRoleError as error:
        return error.status, error.code
    return "saved"


async def _untouched(db: AsyncSession, role_id: str) -> bool:
    stored = (await db.execute(select(WorkRole.name, WorkRole.trusted, WorkRole.version).where(
        WorkRole.id == role_id))).first()
    events = await db.scalar(select(func.count()).select_from(WorkRoleAuditEvent).where(
        WorkRoleAuditEvent.target_id == role_id))
    return stored is not None and tuple(stored) == ("Before", False, 1) and events == 0


async def test_the_image_principal_edits_the_role_of_the_workspace_it_upgrades(db):
    role, service = await _role(db), await service_user(db)
    assert not service.is_active
    with image_role_update(db, service, role.project_id):
        assert await _edit(db, service, role.id) == "saved"
    assert (role.name, role.version, role.updated_by) == ("After", 2, service.id)


async def test_the_exception_ends_with_the_upgrade_and_never_leaves_its_workspace(db):
    role, other, shared = await _role(db), await _role(db), await _role(db, shared=True)
    service = await service_user(db)
    assert await _edit(db, service, role.id) == NOT_FOUND
    with image_role_update(db, service, role.project_id):
        assert await _edit(db, service, other.id) == NOT_FOUND
        assert await _edit(db, service, shared.id) == FORBIDDEN
    with pytest.raises(LookupError), image_role_update(db, service, role.project_id):
        raise LookupError("the upgrade failed")
    assert await _edit(db, service, role.id) == NOT_FOUND
    for row in (role, other, shared):
        assert await _untouched(db, row.id)


async def test_an_upgrade_never_marks_a_role_trusted(db):
    role, service = await _role(db), await service_user(db)
    with image_role_update(db, service, role.project_id):
        assert await _edit(db, service, role.id, "trust") == FORBIDDEN
    assert await _untouched(db, role.id)


@pytest.mark.parametrize("fields", [
    {},
    {"username": SERVICE_USERNAME},
    {"account_type": ACCOUNT_TYPE, "auth_source": ACCOUNT_TYPE},
    {"username": SERVICE_USERNAME, "account_type": ACCOUNT_TYPE},
    {"username": SERVICE_USERNAME, "auth_source": ACCOUNT_TYPE},
], ids=["person", "name", "types", "no-source", "no-type"])
async def test_an_inactive_admin_that_resembles_the_image_principal_is_refused(db, fields):
    role, impostor = await _role(db), await _account(db, **fields)
    with pytest.raises(RuntimeError), image_role_update(db, impostor, role.project_id):
        pytest.fail("Only the image principal may enter maintenance")
    db.info[_SCOPE] = (impostor.id, role.project_id)  # even a forged scope does not make it the principal
    try:
        assert await _edit(db, impostor, role.id) == FORBIDDEN
    finally:
        db.info.pop(_SCOPE)
    assert await _untouched(db, role.id)


@pytest.mark.parametrize("operation", ["update", "trust", "delete"])
@pytest.mark.parametrize("global_admin", [True, False], ids=["platform-admin", "workspace-admin"])
async def test_a_deactivated_admin_is_refused_also_beside_an_open_upgrade(db, operation, global_admin):
    role, service = await _role(db), await service_user(db)
    person = await _account(db, admin=global_admin, is_active=True)
    db.add(UserProject(user_id=person.id, project_id=role.project_id, role="admin"))
    await db.flush()
    with image_role_update(db, service, role.project_id):
        await db.execute(update(User).where(User.id == person.id).values(is_active=False)
                         .execution_options(synchronize_session=False))
        assert person.is_active  # the session still holds the account as active
        assert await _edit(db, person, role.id, operation) in (FORBIDDEN, NOT_FOUND)
    assert await _untouched(db, role.id)


async def _lose_admin_role(db: AsyncSession, service: User, _role: WorkRole) -> None:
    await db.execute(delete(UserRole).where(UserRole.user_id == service.id))


async def _become_a_person(db: AsyncSession, service: User, _role: WorkRole) -> None:
    await db.execute(update(User).where(User.id == service.id).values(account_type="human")
                     .execution_options(synchronize_session=False))


async def _become_private(db: AsyncSession, _service: User, role: WorkRole) -> None:
    await db.execute(update(Project).where(Project.id == role.project_id).values(access_mode="private")
                     .execution_options(synchronize_session=False))


@pytest.mark.parametrize("change", [_lose_admin_role, _become_a_person, _become_private])
async def test_the_image_principal_is_judged_again_under_the_role_lock(db, monkeypatch, change):
    role, service = await _role(db), await service_user(db)
    get, locks = db.get, []

    async def changed_before_lock(entity: Any, ident: Any, **options: Any) -> Any:
        if entity is WorkRole and options.get("with_for_update"):
            locks.append(ident)
            await change(db, service, role)
        return await get(entity, ident, **options)

    with image_role_update(db, service, role.project_id):
        monkeypatch.setattr(db, "get", changed_before_lock)
        assert await _edit(db, service, role.id) == FORBIDDEN
    assert locks == [role.id] and await _untouched(db, role.id)
