"""The user message a thread is rewound to, for a user message or the answer it got."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import Message, Session


async def resolve_chat_rerun_target_message(
    db: AsyncSession,
    *,
    session: Session,
    message: Message,
) -> Message:
    if str(message.session_id or "") != str(session.id or ""):
        raise ValueError("Target message does not belong to the selected session")
    role = str(message.role or "").strip()
    if role == "user":
        return message
    if role != "assistant":
        raise ValueError("Only user or assistant messages can be retried from this point")

    ordered_messages = (
        (
            await db.execute(
                select(Message)
                .where(Message.session_id == session.id)
                .order_by(Message.created_at.asc(), Message.id.asc())
            )
        )
        .scalars()
        .all()
    )
    assistant_index = next((index for index, row in enumerate(ordered_messages) if row.id == message.id), -1)
    if assistant_index < 0:
        raise ValueError("Target message is not part of the selected session")
    for index in range(assistant_index - 1, -1, -1):
        candidate = ordered_messages[index]
        if str(candidate.role or "").strip() == "user":
            return candidate
    raise ValueError("No preceding user message exists for this assistant response")


__all__ = ["resolve_chat_rerun_target_message"]
