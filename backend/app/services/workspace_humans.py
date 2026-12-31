"""The active people of a Workspace: direct members and members of its active groups, never service accounts."""

from __future__ import annotations

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import IdentityGroup, Project, ProjectGroup, User, UserGroup, UserProject


async def active_human(db: AsyncSession, user_id: str) -> User | None:
    return (await db.execute(select(User).where(User.id == user_id, User.is_active.is_(True),
        User.account_type == "human").execution_options(populate_existing=True))).scalar_one_or_none()


async def workspace_humans(db: AsyncSession, project_id: str | None) -> dict[str, User]:
    # Never the admin cross-Workspace shortcut.
    if not project_id:
        return {}
    project = await db.get(Project, project_id, populate_existing=True)
    if project is None or not project.is_active:
        return {}
    direct = select(UserProject.user_id).where(UserProject.project_id == project_id)
    groups = (select(UserGroup.user_id).join(IdentityGroup, IdentityGroup.id == UserGroup.group_id)
              .join(ProjectGroup, ProjectGroup.group_id == IdentityGroup.id)
              .where(ProjectGroup.project_id == project_id, IdentityGroup.is_active.is_(True)))
    users = (await db.execute(select(User).where(User.is_active.is_(True), User.account_type == "human",
        or_(User.id.in_(direct), User.id.in_(groups))).execution_options(populate_existing=True))).scalars().all()
    return {user.id: user for user in users}


__all__ = ["active_human", "workspace_humans"]
