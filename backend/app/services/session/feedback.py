"""Which answers a person may rate: assistant messages of their own sessions."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.exceptions.api import ConflictError
from app.exceptions.base import NotFoundError
from app.exceptions.contract import with_error_contract

from ...models import Message, Session


def _refused(exception: Exception, *, error_code: str) -> Exception:
    return with_error_contract(exception, error_code=error_code, retryable=False)


async def _own_session(db: AsyncSession, session_id: str, user_id: str) -> Session | None:
    result = await db.execute(select(Session).where(Session.id == session_id, Session.user_id == user_id))
    return result.scalar_one_or_none()


async def load_feedback_target(
    db: AsyncSession, session_id: str, message_id: str, user_id: str
) -> tuple[Session, Message]:
    session = await _own_session(db, session_id, user_id)
    if not session:
        raise _refused(NotFoundError("Session"), error_code="session_feedback_session_not_found")
    result = await db.execute(select(Message).where(Message.id == message_id, Message.session_id == session_id))
    message = result.scalar_one_or_none()
    if not message:
        raise _refused(NotFoundError("Message"), error_code="session_feedback_message_not_found")
    if message.role != "assistant":
        raise _refused(
            ConflictError("Only assistant messages can be rated"), error_code="session_feedback_assistant_only"
        )
    return session, message


async def require_own_session(db: AsyncSession, *, session_id: str, user_id: str) -> None:
    if not await _own_session(db, session_id, user_id):
        raise LookupError("session_not_found")


__all__ = ["load_feedback_target", "require_own_session"]
