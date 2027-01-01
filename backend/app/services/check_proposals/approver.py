"""Who decides on a Workspace's lessons and checks: the roles its ``approver_permission`` setting names."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import Project, User
from ..access_control import get_project_role_for_user
from ..check_proposal_store.settings import PERMISSION_ROLES, value


async def _own_role(db: AsyncSession, user_id: str, project_id: str) -> str | None:
    from ..workspace_access.memberships import get_project_access_details

    # The Workspace's own membership (direct, assigned or through a group), never the platform-admin shortcut that
    # resolves every platform admin to "admin": a platform admin who owns a Workspace is its owner.
    for item in await get_project_access_details(user_id, db):
        if item["id"] == project_id:
            return str(item.get("role") or "") or None
    return None


def _canonical_id(workspace_id: str) -> str | None:
    # Only the canonical UUID text form names a Workspace here; upper-case hex is the same id.
    try:
        canonical = str(uuid.UUID(workspace_id))
    except (AttributeError, TypeError, ValueError):
        return None
    return canonical if canonical == workspace_id.lower() else None


async def may_approve(db: AsyncSession, user: User, workspace_id: str) -> bool:
    project_id = _canonical_id(workspace_id)
    # The active Workspace is checked before the role: a platform admin resolves a role for one that does not exist.
    project = await db.scalar(select(Project).where(Project.id == project_id, Project.is_active.is_(True))
                              ) if project_id else None
    if project is None:
        return False
    role = await get_project_role_for_user(db, user.id, project_id)
    if role is None:
        return False
    allowed = PERMISSION_ROLES[value(project.config, "approver_permission")]
    return role in allowed or await _own_role(db, user.id, project_id) in allowed


__all__ = ["may_approve"]
