"""Sharing a chat session with other users. Who may open one is decided in ``session_contracts.access``."""

from __future__ import annotations

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import SessionCollaborator, User
from ...time_utils import utc_now
from ..session_contracts.access import get_session_access_role, list_accessible_sessions, require_session_access
from ..team_notification import create_notification

COLLABORATOR_ROLES = {"observer", "contributor"}


def serialize_collaborator(row: SessionCollaborator) -> dict:
    return {
        "session_id": row.session_id,
        "user_id": row.user_id,
        "role": row.role,
        "invited_by": row.invited_by,
        "joined_at": row.joined_at.isoformat() if row.joined_at else None,
    }


async def list_session_collaborators(db: AsyncSession, *, session_id: str, current_user: User) -> list[dict]:
    await require_session_access(db, session_id=session_id, user_id=current_user.id)
    rows = (
        (
            await db.execute(
                select(SessionCollaborator)
                .where(SessionCollaborator.session_id == session_id)
                .order_by(SessionCollaborator.joined_at.asc())
            )
        )
        .scalars()
        .all()
    )
    return [serialize_collaborator(row) for row in rows]


async def add_session_collaborator(
    db: AsyncSession,
    *,
    session_id: str,
    current_user: User,
    target_user_id: str,
    role: str,
) -> dict:
    session, access_role = await require_session_access(
        db,
        session_id=session_id,
        user_id=current_user.id,
        require_write=True,
    )
    if access_role not in {"owner", "contributor"}:
        raise HTTPException(status_code=403, detail="Contributor access required")
    normalized_role = str(role or "").strip().lower()
    if normalized_role not in COLLABORATOR_ROLES:
        raise HTTPException(status_code=400, detail="Invalid collaborator role")
    if target_user_id == session.user_id:
        raise HTTPException(status_code=400, detail="Session owner is already primary")
    target_user = await db.get(User, target_user_id)
    if target_user is None or not target_user.is_active:
        raise HTTPException(status_code=404, detail="User not found")
    row = await db.get(SessionCollaborator, {"session_id": session_id, "user_id": target_user_id})
    if row is None:
        row = SessionCollaborator(
            session_id=session_id,
            user_id=target_user_id,
            role=normalized_role,
            invited_by=current_user.id,
        )
        db.add(row)
    else:
        row.role = normalized_role
        row.invited_by = current_user.id
        row.joined_at = utc_now()
    await create_notification(
        db,
        user_id=target_user_id,
        notification_type="session.collaborator_invited",
        title="Session shared with you",
        body=f"You were added as {normalized_role} to a live session.",
        link=f"/chat?session_id={session_id}",
        project_id=session.project_id,
        payload={"session_id": session_id, "role": normalized_role},
    )
    await db.commit()
    return serialize_collaborator(row)


__all__ = [
    "COLLABORATOR_ROLES",
    "add_session_collaborator",
    "get_session_access_role",
    "list_accessible_sessions",
    "list_session_collaborators",
    "require_session_access",
    "serialize_collaborator",
]
