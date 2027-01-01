"""Submitting and reading a person's feedback on an answer. The session's owner decides which answer may be rated and
hands that rule in as ``load_target``."""

from __future__ import annotations

import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.exceptions.api import ConflictError
from app.exceptions.contract import with_error_contract

from ....models import Message, Session, User
from ....models.project.knowledge_memory import MemoryAuthorClass
from ....models.session import MessageFeedback
from ....time_utils import utc_isoformat
from .errors import MemoryRefusedError
from .feedback_capture import record_answer_feedback
from .feedback_contract import TRANSPORT_RATING, parse_answer_feedback
from .feedback_query import own_feedback_entries

# (db, session_id, message_id, user_id) -> the person's own session and its rateable answer, or a refusal raised.
FeedbackTargetLoader = Callable[[AsyncSession, str, str, str], Awaitable[tuple[Session, Message]]]


@dataclass(frozen=True, slots=True)
class SessionFeedbackRecord:
    id: str
    message_id: str
    rating: str
    liked: str | None
    disliked: str | None
    aspects: dict[str, str]
    created_at: str
    updated_at: str


# The explicit lobe state of a refused feedback, as the transports render it.
REFUSAL_HTTP_STATUS = {"invalid_request": 422, "denied": 422, "not_found": 404, "needs_configuration": 409}


class SessionFeedbackRefusedError(ConflictError):
    def __init__(self, error: MemoryRefusedError) -> None:
        super().__init__(error.message)
        self.reason = error.reason
        self.state = error.state

    @property
    def http_status(self) -> int:
        return REFUSAL_HTTP_STATUS.get(self.state, 422)


def refused_feedback(error: MemoryRefusedError) -> Exception:
    return with_error_contract(
        SessionFeedbackRefusedError(error), error_code=f"session_feedback_{error.reason}", retryable=False
    )


async def submit_session_message_feedback(
    db: AsyncSession,
    *,
    load_target: FeedbackTargetLoader,
    session_id: str,
    message_id: str,
    rating: object,
    liked: object = None,
    disliked: object = None,
    aspects: object = None,
    user_id: str,
    submitted_by_agent: bool = False,
) -> SessionFeedbackRecord:
    # The lobe record and the transport row (read by analytics, no text) commit together; a refusal writes nothing.
    try:
        feedback = parse_answer_feedback(rating=rating, liked=liked, disliked=disliked, aspects=aspects)
    except MemoryRefusedError as error:
        raise refused_feedback(error) from None
    session, message = await load_target(db, session_id, message_id, user_id)
    transport = (
        await db.execute(
            select(MessageFeedback).where(
                MessageFeedback.message_id == message_id, MessageFeedback.user_id == user_id
            )
        )
    ).scalar_one_or_none()
    user = await db.get(User, user_id)
    try:
        recorded = await record_answer_feedback(
            db,
            user=user,
            session=session,
            message=message,
            feedback=feedback,
            author_class=MemoryAuthorClass.MODEL_INFERRED if submitted_by_agent else MemoryAuthorClass.HUMAN_STATED,
        )
    except MemoryRefusedError as error:
        # Every refusal happens before anything is written.
        raise refused_feedback(error) from None
    if not submitted_by_agent:  # analytics counts people's ratings
        if transport is None:
            transport = MessageFeedback(id=str(uuid.uuid4()), message_id=message_id, user_id=user_id)
            db.add(transport)
        transport.rating = TRANSPORT_RATING[feedback.rating]
        transport.comment = None
    await db.commit()
    entries = await own_feedback_entries(db, user_id=user_id, message_ids=[recorded.feedback.message_id])
    return _feedback_record(entries[0])


async def own_message_feedback(db: AsyncSession, *, message_id: str, user_id: str) -> SessionFeedbackRecord | None:
    entries = await own_feedback_entries(db, user_id=user_id, message_ids=[message_id])
    return _feedback_record(entries[0]) if entries else None


def _feedback_record(entry: dict) -> SessionFeedbackRecord:
    return SessionFeedbackRecord(
        id=entry["id"],
        message_id=entry["message_id"],
        rating=entry["rating"],
        liked=entry["liked"],
        disliked=entry["disliked"],
        aspects=dict(entry["aspects"]),
        created_at=utc_isoformat(entry["created_at"]) or "",
        updated_at=utc_isoformat(entry["updated_at"]) or "",
    )


__all__ = [
    "FeedbackTargetLoader",
    "SessionFeedbackRecord",
    "SessionFeedbackRefusedError",
    "own_message_feedback",
    "refused_feedback",
    "submit_session_message_feedback",
]
