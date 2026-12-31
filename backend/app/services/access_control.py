"""Project-level access control helpers. Every route that takes a ``project_id`` must call ``require_project_access``
first."""

from __future__ import annotations

from dataclasses import dataclass

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import Project, Role, UserRole
from .workspace_access import private_workspace
from .workspace_access.access_decision import active_identity, decision, outside_binding
from .workspace_access.memberships import get_project_access_details


@dataclass(frozen=True, slots=True)
class ProjectScopeContext:
    user_id: str
    project_id: str
    project_role: str
    project_admin: bool


async def user_is_admin(db: AsyncSession, user_id: str) -> bool:
    rows = await db.execute(
        select(Role.name)
        .join(UserRole, UserRole.role_id == Role.id)
        .where(UserRole.user_id == user_id)
    )
    return "admin" in {str(r[0]).strip().lower() for r in rows.all()}


async def get_project_role_for_user(
    db: AsyncSession,
    user_id: str,
    project_id: str,
) -> str | None:
    if outside_binding(user_id, project_id):
        decision(user_id, project_id, "workspace.read", allowed=False, refusal="outside_workspace_binding")
        return None
    role = await _project_role(db, user_id, project_id)
    if not await active_identity(db, user_id):
        decision(user_id, project_id, "workspace.read", allowed=False, refusal="inactive_identity")
        return None
    check = decision(user_id, project_id, "workspace.read", allowed=role is not None, refusal="workspace_unavailable")
    return role if check.allowed else None


async def _project_role(db: AsyncSession, user_id: str, project_id: str) -> str | None:
    # Admins get ``admin`` everywhere except in another's private Workspace and, on a Workspace-bound key, outside it.
    private = await private_workspace.private_project(db, project_id)
    if private is not None:
        return private_workspace.private_role(private, user_id)
    if await user_is_admin(db, user_id):
        return "admin"
    access = await get_project_access_details(user_id, db)
    for item in access:
        if item["id"] == project_id:
            return item.get("role", "member")
    return None


WORKSPACE_NOT_FOUND_MESSAGE = "The named Workspace does not exist."


def workspace_not_found() -> HTTPException:
    # Unknown and not-a-member answer the same 404, so an outsider never learns whether a Workspace exists.
    return HTTPException(status_code=404, detail={"code": "project_not_found", "message": WORKSPACE_NOT_FOUND_MESSAGE})


async def require_existing_workspace(db: AsyncSession, user_id: str, project_id: str | None) -> None:
    # Somebody else's private Workspace does not exist for the caller, platform admins included.
    if not project_id:
        return
    project = await db.get(Project, project_id)
    if project is None or private_workspace.foreign_private(project, user_id):
        raise workspace_not_found()


async def require_visible_workspace(db: AsyncSession, user_id: str, project_id: str | None) -> None:
    # Unknown and not-a-member answer the same 404 before the route's own permission rule can answer differently.
    if project_id and not await workspace_visible(db, user_id, project_id):
        raise workspace_not_found()


async def workspace_visible(db: AsyncSession, user_id: str, project_id: str) -> bool:
    # A record bound to a Workspace the caller does not see answers like a missing record.
    if await db.get(Project, project_id) is None:
        return False
    return await get_project_role_for_user(db, user_id, project_id) is not None


async def require_project_access(
    db: AsyncSession,
    user_id: str,
    project_id: str | None,
    *,
    require_admin: bool = False,
) -> None:
    if not project_id:
        return
    await require_existing_workspace(db, user_id, project_id)

    role = await get_project_role_for_user(db, user_id, project_id)
    if role is None:
        raise workspace_not_found()

    if require_admin and role not in {"admin", "owner"}:
        raise HTTPException(
            status_code=403,
            detail="Project admin or owner role required for this action.",
        )


async def require_project_scope(
    db: AsyncSession,
    user_id: str,
    project_id: str | None,
    *,
    require_admin: bool = False,
) -> ProjectScopeContext:
    # Fail closed when the scope is missing.

    resolved_project_id = str(project_id or "").strip()
    if not resolved_project_id:
        raise HTTPException(status_code=400, detail="Project scope is required for this operation.")

    role = await get_project_role_for_user(db, user_id, resolved_project_id)
    if role is None or await db.get(Project, resolved_project_id) is None:
        raise workspace_not_found()
    project_admin = role in {"admin", "owner"}
    if require_admin and not project_admin:
        raise HTTPException(
            status_code=403,
            detail="Project admin or owner role required for this action.",
        )
    return ProjectScopeContext(
        user_id=user_id,
        project_id=resolved_project_id,
        project_role=role,
        project_admin=project_admin,
    )


async def assert_user_owns_resource(
    resource_user_id: str,
    requesting_user_id: str,
    db: AsyncSession,
    *,
    error_detail: str = "Access denied: you do not own this resource.",
) -> None:
    if resource_user_id == requesting_user_id:
        return
    if await user_is_admin(db, requesting_user_id):
        return
    raise HTTPException(status_code=403, detail=error_detail)
