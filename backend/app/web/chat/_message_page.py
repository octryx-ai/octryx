"""The rows behind one page of a thread's messages: messages, tool calls, traces, feedback and author names."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import Message, ToolCall, TurnTrace, User
from ...models import Session as AgentSession
from ...services.knowledge.memory.feedback_query import own_feedback_entries

__all__ = ["MessagePageBundle", "load_message_page_bundle"]


@dataclass(slots=True)
class MessagePageBundle:
    messages: list[Message]
    tool_calls: list[ToolCall]
    turn_trace_rows: list[tuple[str | None, str, str | None, str | None]]
    feedbacks: list[dict]
    has_more: bool
    authors: dict[str, str] = field(default_factory=dict)  # user id -> the name a user message is shown under


async def _author_names(db: AsyncSession, messages: list[Message], owner_id: str | None) -> dict[str, str]:
    author_ids = {message.author_user_id or owner_id for message in messages if message.author_user_id or owner_id}
    if not author_ids:
        return {}
    rows = await db.execute(select(User.id, User.display_name, User.username).where(User.id.in_(author_ids)))
    return {str(user_id): str(display_name or username or "") for user_id, display_name, username in rows.all()}


async def _before_clause(db: AsyncSession, session_id: str, message_id: str) -> Any | None:
    boundary = (
        await db.execute(
            select(Message.id, Message.created_at).where(Message.id == message_id, Message.session_id == session_id)
        )
    ).one_or_none()
    if boundary is None:
        return None
    boundary_id, boundary_created_at = boundary
    return or_(
        Message.created_at < boundary_created_at,
        and_(Message.created_at == boundary_created_at, Message.id < boundary_id),
    )


async def _tool_calls(db: AsyncSession, session_id: str, message_ids: list[str]) -> list[ToolCall]:
    if not message_ids:
        return []
    query = select(ToolCall).where(ToolCall.session_id == session_id, ToolCall.message_id.in_(message_ids))
    return (await db.execute(query.order_by(ToolCall.created_at.asc(), ToolCall.id.asc()))).scalars().all()


async def _turn_trace_rows(db: AsyncSession, session_id: str, message_ids: list[str]) -> list[Any]:
    if not message_ids:
        return []
    query = select(TurnTrace.message_id, TurnTrace.id, TurnTrace.provider, TurnTrace.model).where(
        TurnTrace.session_id == session_id, TurnTrace.message_id.in_(message_ids)
    )
    return (await db.execute(query.order_by(TurnTrace.created_at.asc()))).all()


async def load_message_page_bundle(
    db: AsyncSession,
    *,
    session: AgentSession,
    user: User,
    limit: int,
    before_message_id: str | None = None,
) -> MessagePageBundle:
    filters = [Message.session_id == session.id]
    if before_message_id:
        before = await _before_clause(db, session.id, before_message_id)
        if before is None:
            return MessagePageBundle(messages=[], tool_calls=[], turn_trace_rows=[], feedbacks=[], has_more=False)
        filters.append(before)
    query = select(Message).where(*filters).order_by(Message.created_at.desc(), Message.id.desc()).limit(limit + 1)
    newest_first = (await db.execute(query)).scalars().all()
    messages = list(reversed(newest_first[:limit]))
    message_ids = [message.id for message in messages]
    return MessagePageBundle(
        messages=messages,
        tool_calls=await _tool_calls(db, session.id, message_ids),
        turn_trace_rows=await _turn_trace_rows(db, session.id, message_ids),
        # The viewer's own answer feedback, from the Memory lobe (``knowledge_answer_feedback``).
        feedbacks=await own_feedback_entries(db, user_id=str(user.id), message_ids=message_ids),
        has_more=len(newest_first) > limit,
        authors=await _author_names(db, messages, session.user_id),
    )
