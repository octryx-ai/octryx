"""Errors and who-may-edit checks of the work-role admin API."""
from __future__ import annotations

from typing import Any

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import User
from ...models.runtime.work_role_model import WorkRole
from ..workspace_access.access_decision import active_identity
from .image_scope import image_may_change

PLATFORM_ADMIN = "a platform admin"
WORKSPACE_ADMIN = "a Workspace admin or a person with the function 'Assign roles' in this Workspace"


class WorkRoleError(Exception):
    def __init__(self, code: str, message: str, status: int = 409, **extra: Any) -> None:
        super().__init__(message)
        self.code, self.message, self.status, self.extra = code, message, status, extra

    def http(self) -> HTTPException:
        return HTTPException(self.status, detail={"code": self.code, "message": self.message, **self.extra})


def version_conflict(kind: str) -> WorkRoleError:
    return WorkRoleError("version_conflict", f"The {kind} changed meanwhile; read it again.", 409)


async def is_platform_admin(db: AsyncSession, user: User) -> bool:
    from app.services.authorization.authority import is_global_admin

    return await is_global_admin(db, user.id)


async def require_platform_admin(db: AsyncSession, user: User, setting: str) -> None:
    if not await is_platform_admin(db, user):
        raise WorkRoleError("forbidden", f"Only a platform admin changes {setting}.", 403, setting=setting,
                            who_can_change=PLATFORM_ADMIN)


async def may_admin_workspace(db: AsyncSession, user: User, workspace_id: str) -> bool:
    from ..access_control import get_project_role_for_user
    from .effective import held_roles_by_user
    from .seeds import ASSIGN_ROLES

    if await is_platform_admin(db, user):
        return True
    if await get_project_role_for_user(db, user.id, workspace_id) in {"admin", "owner"}:
        return True
    held = (await held_roles_by_user(db, workspace_id, [user.id]))[user.id]
    return any(ASSIGN_ROLES in role.functions for role in held)


async def require_workspace_admin(db: AsyncSession, user: User, workspace_id: str, setting: str) -> None:
    if not await may_admin_workspace(db, user, workspace_id):
        raise WorkRoleError("forbidden", f"Only {WORKSPACE_ADMIN} changes {setting}.", 403, setting=setting,
                            who_can_change=WORKSPACE_ADMIN)


async def require_scope_admin(db: AsyncSession, user: User, workspace_id: str | None, setting: str) -> None:
    if workspace_id is None:
        await require_platform_admin(db, user, setting)
    else:
        await require_workspace_admin(db, user, workspace_id, setting)


async def _require_active_scope_admin(db: AsyncSession, user: User, workspace_id: str | None, setting: str) -> None:
    # A platform admin role or a role assignment outlives the deactivation of the account.
    if not await active_identity(db, user.id) and not await image_may_change(db, user, workspace_id, setting):
        raise WorkRoleError("forbidden", f"Only an active account changes {setting}.", 403, setting=setting,
                            who_can_change=PLATFORM_ADMIN if workspace_id is None else WORKSPACE_ADMIN)
    await require_scope_admin(db, user, workspace_id, setting)


async def role_locked_for_edit(db: AsyncSession, user: User, role: WorkRole, setting: str) -> WorkRole:
    # The role, locked and read again once the caller may edit it: the seed upgrade at a platform start and other
    # admins change roles too, so the version is compared under the lock.
    role_id, workspace_id = role.id, role.project_id
    await _require_active_scope_admin(db, user, workspace_id, setting)
    locked = await db.get(WorkRole, role_id, populate_existing=True, with_for_update=True)
    # The lock may have waited while the caller lost the right or the account; the role version does not show that.
    await _require_active_scope_admin(db, user, workspace_id, setting)
    if locked is None:
        raise WorkRoleError("role_not_found", "Role not found.", 404)
    return locked


__all__ = ["PLATFORM_ADMIN", "WORKSPACE_ADMIN", "WorkRoleError", "is_platform_admin", "may_admin_workspace",
           "require_platform_admin", "require_scope_admin", "require_workspace_admin", "role_locked_for_edit",
           "version_conflict"]
