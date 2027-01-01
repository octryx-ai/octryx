"""Who may see a private Workspace: its owner, nobody else, platform admins included."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from sqlalchemy import and_, column, select, table
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import Project

PRIVATE_ACCESS_MODE = "private"
OWNER_ROLE = "owner"

# Which Workspaces are private and whose, whoever reads: the Workspace filter hides other people's private Workspaces,
# and a check that must tell them apart from shared ones cannot read them through it.
_PRIVACY = table("projects", column("id"), column("access_mode"), column("owner_user_id"))
_SESSION_WORKSPACE = table("sessions", column("id"), column("project_id"))


@dataclass(frozen=True)
class PrivateWorkspace:
    id: str
    owner_user_id: str | None
    access_mode: str = PRIVATE_ACCESS_MODE


def is_private(project: Project | PrivateWorkspace | None) -> bool:
    return project is not None and project.access_mode == PRIVATE_ACCESS_MODE


def private_role(project: Project | PrivateWorkspace | None, user_id: str) -> str | None:
    if not is_private(project):
        return None
    return OWNER_ROLE if project.owner_user_id and str(project.owner_user_id) == str(user_id) else None


def foreign_private(project: Project | PrivateWorkspace | None, user_id: str) -> bool:
    return is_private(project) and private_role(project, user_id) is None


async def private_project(db: AsyncSession, project_id: str) -> PrivateWorkspace | None:
    if not project_id:
        return None
    row = (await db.execute(select(_PRIVACY.c.owner_user_id).where(
        _PRIVACY.c.id == str(project_id), _PRIVACY.c.access_mode == PRIVATE_ACCESS_MODE))).first()
    return PrivateWorkspace(str(project_id), row[0]) if row is not None else None


async def owns_private_workspace(db: AsyncSession, user_id: str) -> bool:
    # Whoever reads: ``owned_private_workspace`` finds nothing for a viewer the Workspace is hidden from.
    return (await db.execute(select(_PRIVACY.c.id).where(
        _PRIVACY.c.access_mode == PRIVATE_ACCESS_MODE, _PRIVACY.c.owner_user_id == str(user_id)))).first() is not None


def _foreign_private_ids(user_id: str):
    return select(_PRIVACY.c.id).where(_PRIVACY.c.access_mode == PRIVATE_ACCESS_MODE,
                                       (_PRIVACY.c.owner_user_id != str(user_id)) | _PRIVACY.c.owner_user_id.is_(None))


async def hidden_private_ids(db: AsyncSession, user_id: str) -> set[str]:
    return {str(row[0]) for row in (await db.execute(_foreign_private_ids(user_id))).all()}


def outside_foreign_private(column, user_id: str):
    return column.is_(None) | column.not_in(_foreign_private_ids(user_id))


def foreign_private_filter(user_id: str):
    return (Project.access_mode != PRIVATE_ACCESS_MODE) | and_(
        Project.access_mode == PRIVATE_ACCESS_MODE, Project.owner_user_id == str(user_id))


async def refuse_foreign_private(db: AsyncSession, project_id: str, user_id: str) -> bool:
    return foreign_private(await private_project(db, project_id), user_id)


async def refuse_foreign_private_session(db: AsyncSession, session_id: str | None, user_id: str) -> bool:
    workspace_id = (await db.execute(select(_SESSION_WORKSPACE.c.project_id).where(
        _SESSION_WORKSPACE.c.id == str(session_id)))).scalar_one_or_none() if session_id else None
    return bool(workspace_id and await refuse_foreign_private(db, workspace_id, user_id))


def without_foreign_private(project_ids: Iterable[str], hidden: set[str]) -> list[str]:
    return [project_id for project_id in project_ids if project_id not in hidden]


async def owned_private_workspace(db: AsyncSession, user_id: str) -> Project | None:
    return (await db.execute(
        select(Project).where(Project.access_mode == PRIVATE_ACCESS_MODE, Project.owner_user_id == str(user_id))
        .order_by(Project.created_at).limit(1)
    )).scalar_one_or_none()


__all__ = [
    "OWNER_ROLE", "PRIVATE_ACCESS_MODE", "PrivateWorkspace", "foreign_private", "foreign_private_filter",
    "hidden_private_ids", "is_private", "outside_foreign_private", "owned_private_workspace",
    "owns_private_workspace", "private_project", "private_role", "refuse_foreign_private",
    "refuse_foreign_private_session", "without_foreign_private",
]
