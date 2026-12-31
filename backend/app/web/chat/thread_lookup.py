"""One chat thread by its id: the caller's own, and the root it hangs below."""

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import Session as AgentSession

__all__ = ["get_owned_chat_session", "resolve_root_session"]


async def get_owned_chat_session(
    db: AsyncSession,
    *,
    session_id: str,
    user_id: str,
) -> AgentSession:
    session = (
        await db.execute(select(AgentSession).where(AgentSession.id == session_id, AgentSession.user_id == user_id))
    ).scalar_one_or_none()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    return session


async def resolve_root_session(db: AsyncSession, session: AgentSession | None) -> AgentSession | None:
    current = session
    while current and current.parent_session_id:
        parent = await db.get(AgentSession, current.parent_session_id)
        if not parent:
            break
        current = parent
    return current
