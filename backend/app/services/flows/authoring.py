"""Who may author a Workspace's flows: its members, or only its admins, as the Workspace admin sets it; viewers never.
An unknown Workspace and one the person has no role in answer the same 404."""

from __future__ import annotations

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import Project, User
from ..access_control import get_project_role_for_user, workspace_not_found

SETTING_KEY = "flows"
AUTHORS_MEMBERS, AUTHORS_ADMINS = "members", "admins"
AUTHOR_ROLES = {AUTHORS_MEMBERS: frozenset({"owner", "admin", "member"}), AUTHORS_ADMINS: frozenset({"owner", "admin"})}
ADMIN_ROLES = AUTHOR_ROLES[AUTHORS_ADMINS]


def authors_setting(project: Project) -> str:
    value = dict(dict(project.config or {}).get(SETTING_KEY) or {}).get("authors")
    return value if value in AUTHOR_ROLES else AUTHORS_MEMBERS


async def workspace_role(db: AsyncSession, user: User, project_id: str) -> tuple[Project, str]:
    project = await db.get(Project, str(project_id or ""))
    role = await get_project_role_for_user(db, user.id, project.id) if project is not None else None
    if project is None or role is None:
        raise workspace_not_found()
    return project, role


async def require_flow_author(db: AsyncSession, user: User, project_id: str) -> Project:
    project, role = await workspace_role(db, user, project_id)
    if role not in AUTHOR_ROLES[authors_setting(project)]:
        raise HTTPException(status_code=403, detail={
            "code": "flow_author_required",
            "message": "Flows in this Workspace are made by its admins." if authors_setting(project) == AUTHORS_ADMINS
            else "Viewers do not make flows; a member or admin of the Workspace does."})
    return project


async def require_flow_admin(db: AsyncSession, user: User, project_id: str) -> Project:
    project, role = await workspace_role(db, user, project_id)
    if role not in ADMIN_ROLES:
        raise HTTPException(status_code=403, detail={"code": "workspace_admin_required",
                                                     "message": "Only an admin of the Workspace sets this."})
    return project


__all__ = ["AUTHORS_ADMINS", "AUTHORS_MEMBERS", "authors_setting", "require_flow_admin", "require_flow_author",
           "workspace_role"]
