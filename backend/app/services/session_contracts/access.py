"""Who may read or write a chat session: its owner, its collaborators, the team of its Workspace, and holders of a
grant that has not expired."""

from __future__ import annotations

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import Project, Session, SessionAccess, SessionCollaborator, UserProject
from ...time_utils import utc_now


async def get_session_access_role(db: AsyncSession, *, session_id: str, user_id: str) -> str | None:
    session = await db.get(Session, session_id)
    if session is None:
        return None
    if session.user_id == user_id:
        return "owner"
    collaborator = await db.get(SessionCollaborator, {"session_id": session_id, "user_id": user_id})
    if collaborator is not None:
        return str(collaborator.role or "observer")
    if session.project_id and session.project_id in await _get_team_accessible_project_ids(db, user_id):
        return "team_member"
    grant_role = await _session_access_grant_role(db, session_id, user_id)
    if grant_role:
        return grant_role
    return None


async def _get_team_accessible_project_ids(db: AsyncSession, user_id: str) -> set[str]:
    rows = (
        (
            await db.execute(
                select(Project.id).where(
                    Project.access_mode == "team",
                    Project.id.in_(select(UserProject.project_id).where(UserProject.user_id == user_id)),
                )
            )
        )
        .scalars()
        .all()
    )
    return set(rows)


async def require_session_access(
    db: AsyncSession,
    *,
    session_id: str,
    user_id: str,
    require_write: bool = False,
) -> tuple[Session, str]:
    session = await db.get(Session, session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found")
    if session.user_id == user_id:
        return session, "owner"
    collaborator = await db.get(SessionCollaborator, {"session_id": session_id, "user_id": user_id})
    if collaborator is not None:
        role = str(collaborator.role or "observer")
        if require_write and role not in {"contributor"}:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Contributor access required")
        return session, role
    if session.project_id:
        team_project_ids = await _get_team_accessible_project_ids(db, user_id)
        if session.project_id in team_project_ids:
            return session, "team_member"
    grant_role = await _session_access_grant_role(db, session_id, user_id)
    if grant_role:
        if require_write and grant_role not in {"read_write", "admin"}:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Write access required")
        return session, grant_role
    raise HTTPException(status_code=404, detail="Session not found")


async def _private_project_ids(db: AsyncSession, project_ids: set[str]) -> set[str]:
    if not project_ids:
        return set()
    rows = (await db.execute(select(Project.id, Project.access_mode).where(Project.id.in_(project_ids)))).all()
    return {project_id for project_id, mode in rows if mode != "team"}


async def list_accessible_sessions(
    db: AsyncSession, *, user_id: str, project_id: str | None = None
) -> list[tuple[Session, str]]:
    workspace_filter = (Session.project_id == project_id,) if project_id else ()
    owned = (
        (
            await db.execute(
                select(Session)
                .where(Session.user_id == user_id, *workspace_filter)
                .order_by(Session.started_at.desc())
                .limit(50)
            )
        )
        .scalars()
        .all()
    )
    collaborator_rows = (
        await db.execute(
            select(SessionCollaborator, Session)
            .join(Session, Session.id == SessionCollaborator.session_id)
            .where(SessionCollaborator.user_id == user_id, *workspace_filter)
            .order_by(Session.started_at.desc())
            .limit(50)
        )
    ).all()
    listed = [*owned, *(session for _, session in collaborator_rows)]
    private_project_ids = await _private_project_ids(db, {s.project_id for s in listed if s.project_id})

    seen: set[str] = set()
    result: list[tuple[Session, str]] = []
    for session in owned:
        if session.id in seen:
            continue
        access_role = "owner"
        if session.project_id in private_project_ids and session.user_id != user_id:
            access_role = await _session_access_grant_role(db, session.id, user_id)
        seen.add(session.id)
        result.append((session, access_role))
    for collaborator, session in collaborator_rows:
        if session.id in seen:
            continue
        seen.add(session.id)
        result.append((session, str(collaborator.role or "observer")))
    result.sort(key=lambda item: item[0].started_at, reverse=True)
    return result[:50]


async def _session_access_grant_role(db: AsyncSession, session_id: str, user_id: str) -> str:
    grant = (
        await db.execute(
            select(SessionAccess).where(
                SessionAccess.session_id == session_id,
                SessionAccess.user_id == user_id,
                (SessionAccess.expires_at.is_(None)) | (SessionAccess.expires_at > utc_now()),
            )
        )
    ).scalar_one_or_none()
    if grant is None:
        return ""
    return str(grant.access_scope or "read")


__all__ = ["get_session_access_role", "list_accessible_sessions", "require_session_access"]
