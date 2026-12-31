"""Which Workspaces' Work Items a person may see: the one scope rule shared by Secure Work and the Work MCP grants."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import Role, User, UserRole, WorkItem
from .workspace_access.access_decision import active_identity
from .workspace_access.memberships import get_user_project_ids

PLATFORM_ADMIN_ROLE = "admin"


async def platform_role_names(db: AsyncSession, user_id: str) -> set[str]:
    rows = await db.execute(
        select(Role.name).join(UserRole, UserRole.role_id == Role.id).where(UserRole.user_id == user_id)
    )
    return {str(row[0] or "").strip().lower() for row in rows.all()}


async def work_scope_project_ids(db: AsyncSession, current_user: User) -> set[str] | None:
    if not await active_identity(db, current_user.id):
        return set()
    if PLATFORM_ADMIN_ROLE in await platform_role_names(db, current_user.id):
        # A platform admin: every Workspace, also items without one
        return None
    return set(await get_user_project_ids(current_user.id, db))


def work_item_in_scope(scope: set[str] | None, item: WorkItem) -> bool:
    return scope is None or (bool(item.project_id) and item.project_id in scope)


__all__ = ["PLATFORM_ADMIN_ROLE", "platform_role_names", "work_item_in_scope", "work_scope_project_ids"]
