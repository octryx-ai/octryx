"""A person who may edit one work role through exactly one right, the edits, and the ways that right is lost.
Holds no tests by design."""
from __future__ import annotations

import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import IdentityProvider, Project, Role, User, UserIdentity, UserProject, UserRole
from app.models.runtime.work_role_model import WorkRole, WorkRoleAssignment, WorkRoleAuditEvent
from app.services.data_access import platform_maintenance
from app.services.work_role_model.admin_catalog import delete_role, set_trusted, update_role
from app.services.work_role_model.errors import WorkRoleError
from app.services.work_role_model.seeds import ensure_seed_catalog
from tests.support.work_role_startup_support import Factory
from tests.work_role_support import assign_seed_role

CLAIM = "octryx-role-admins"
UNCHANGED = ("Before", False, 1)
EDITED = {"update": ("After", False, 2), "trust": ("Before", True, 2), "delete": None}


@dataclass(frozen=True)
class RoleWorld:
    factory: Factory
    editor_id: str
    colleague_id: str
    workspace_id: str
    role_id: str

    async def stored_role(self) -> tuple[str, bool, int] | None:
        async with self.factory() as db, platform_maintenance("test: read the stored role"):
            row = (await db.execute(select(WorkRole.name, WorkRole.trusted, WorkRole.version).where(
                WorkRole.id == self.role_id))).first()
            return tuple(row) if row else None

    async def audited_edits(self) -> int:
        async with self.factory() as db, platform_maintenance("test: read the role history"):
            return await db.scalar(select(func.count()).select_from(WorkRoleAuditEvent).where(
                WorkRoleAuditEvent.target_id == self.role_id))


Change = Callable[[AsyncSession, RoleWorld], Awaitable[None]]


# --- the one right the editor holds ---------------------------------------------------------------------------------

async def _platform_admin(db: AsyncSession, world: RoleWorld) -> None:
    role_id = await db.scalar(select(Role.id).where(Role.name == "admin"))
    if role_id is None:
        role_id = str(uuid.uuid4())
        db.add(Role(id=role_id, name="admin"))
        await db.flush()
    db.add(UserRole(user_id=world.editor_id, role_id=role_id))


async def _workspace_admin(db: AsyncSession, world: RoleWorld) -> None:
    db.add(UserProject(user_id=world.editor_id, project_id=world.workspace_id, role="admin"))


async def _assigned_role(db: AsyncSession, world: RoleWorld) -> None:
    db.add(UserProject(user_id=world.editor_id, project_id=world.workspace_id, role="member"))
    await assign_seed_role(db, world.workspace_id, "workspace_admin", user_id=world.editor_id)


async def _sso_claim(db: AsyncSession, world: RoleWorld) -> None:
    db.add(UserProject(user_id=world.editor_id, project_id=world.workspace_id, role="member"))
    provider = IdentityProvider(name="Role SSO", provider_type="oidc", is_active=True)
    db.add(provider)
    await db.flush()
    db.add(UserIdentity(user_id=world.editor_id, provider_id=provider.id, subject=world.editor_id,
                        sso_groups_json=[CLAIM], sso_roles_json=[]))
    await ensure_seed_catalog(db)
    role_id = await db.scalar(select(WorkRole.id).where(WorkRole.key == "workspace_admin",
                                                        WorkRole.project_id.is_(None)))
    db.add(WorkRoleAssignment(project_id=world.workspace_id, role_id=role_id, subject_kind="sso_group",
                              claim_value=CLAIM, subject_key=CLAIM))


# --- how it is lost -------------------------------------------------------------------------------------------------

async def deactivate_account(db: AsyncSession, world: RoleWorld) -> None:
    await db.execute(update(User).where(User.id == world.editor_id).values(is_active=False))


async def _lose_platform_admin(db: AsyncSession, world: RoleWorld) -> None:
    await db.execute(delete(UserRole).where(UserRole.user_id == world.editor_id))


async def _lose_workspace_admin(db: AsyncSession, world: RoleWorld) -> None:
    await db.execute(update(UserProject).where(UserProject.user_id == world.editor_id).values(role="member"))


async def _lose_assigned_role(db: AsyncSession, world: RoleWorld) -> None:
    await db.execute(update(WorkRoleAssignment).where(WorkRoleAssignment.user_id == world.editor_id)
                     .values(is_active=False))


async def _lose_sso_claim(db: AsyncSession, world: RoleWorld) -> None:
    await db.execute(update(UserIdentity).where(UserIdentity.user_id == world.editor_id).values(sso_groups_json=[]))


@dataclass(frozen=True)
class Right:
    grant: Change
    revoke: Change
    global_role: bool = False


RIGHTS = {
    "platform_admin": Right(_platform_admin, _lose_platform_admin, global_role=True),
    "workspace_admin": Right(_workspace_admin, _lose_workspace_admin),
    "assigned_role": Right(_assigned_role, _lose_assigned_role),
    "sso_claim": Right(_sso_claim, _lose_sso_claim),
}


async def seed_world(factory: Factory, right: Right) -> RoleWorld:
    # Rows of their own for every scenario, so scenarios can share one database.
    world = RoleWorld(factory, *(str(uuid.uuid4()) for _ in range(4)))
    async with factory() as db, platform_maintenance("test: seed a role and its editor"):
        for user_id in (world.editor_id, world.colleague_id):
            db.add(User(id=user_id, username=user_id, email=f"{user_id}@example.com", password_hash="x",
                        is_active=True))
        db.add(Project(id=world.workspace_id, name=f"Workspace {world.workspace_id}"))
        await db.flush()
        await right.grant(db, world)
        scope = {} if right.global_role else {"project_id": world.workspace_id, "scope_key": world.workspace_id}
        db.add(WorkRole(id=world.role_id, key=f"r{uuid.uuid4().hex[:12]}", name="Before", **scope))
        await db.commit()
    return world


async def commit_change(world: RoleWorld, change: Change) -> None:
    async with world.factory() as db, platform_maintenance("test: another admin's change"):
        await change(db, world)
        await db.commit()


async def edit_role(db: AsyncSession, world: RoleWorld, operation: str) -> str:
    # One request: the editor and the sign-in identity are already loaded in the session that waits for the lock.
    async with platform_maintenance("test: an admin edits a role"):
        editor = await db.get(User, world.editor_id)
        loaded = (await db.execute(select(UserIdentity).where(UserIdentity.user_id == world.editor_id))).scalars().all()
        try:
            if operation == "update":
                await update_role(db, editor, world.role_id, {"name": "After", "expected_version": 1})
            elif operation == "trust":
                await set_trusted(db, editor, world.role_id,
                                  {"trusted": True, "reason": "test", "expected_version": 1})
            else:
                await delete_role(db, editor, world.role_id)
        except WorkRoleError as error:
            await db.rollback()
            return f"{error.status} {error.code}"
        await db.commit()
        del loaded  # held until here: the identity map only keeps what is still referenced
    return "saved"


__all__ = ["EDITED", "RIGHTS", "UNCHANGED", "Change", "Right", "RoleWorld", "commit_change", "deactivate_account",
           "edit_role", "seed_world"]
