"""Who decides on a Workspace's lessons and checks: the roles its ``approver_permission`` setting names."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from ...models import Project, User
from .settings import PERMISSION_ROLES, value


async def _own_role(db: AsyncSession, user_id: str, project_id: str) -> str | None:
    from ..project.service import get_project_access_details

    # The Workspace's own membership (direct, assigned or through a group), never the platform-admin shortcut that
    # resolves every platform admin to "admin": a platform admin who owns a Workspace is its owner.
    for item in await get_project_access_details(user_id, db):
        if item["id"] == project_id:
            return str(item.get("role") or "") or None
    return None


async def may_approve(db: AsyncSession, user: User, workspace_id: str) -> bool:
    from ..knowledge.access.authorization import authorize_workspace
    from ..knowledge.ledger.errors import EvidenceLedgerError

    try:
        authorized = await authorize_workspace(db, current_user=user, workspace_id=workspace_id)
    except EvidenceLedgerError:
        return False
    if authorized.on_behalf_of is not None:
        return False
    project = await db.get(Project, authorized.project_id)
    allowed = PERMISSION_ROLES[value(project.config if project is not None else None, "approver_permission")]
    return authorized.role in allowed or await _own_role(db, user.id, authorized.project_id) in allowed


__all__ = ["may_approve"]
