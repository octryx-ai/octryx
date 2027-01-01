"""Messages past their retention date, without the answer corrections that quote them."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import KnowledgeAnswerCorrection, Message


# The quoted answer and any dependent review must follow the retention policy.
async def take_expired_messages(db: AsyncSession, cutoff: datetime) -> Sequence[Message]:
    messages = (await db.execute(select(Message).where(Message.created_at < cutoff))).scalars().all()
    await db.execute(delete(KnowledgeAnswerCorrection).where(
        KnowledgeAnswerCorrection.message_id.in_(select(Message.id).where(Message.created_at < cutoff))))
    return messages


__all__ = ["take_expired_messages"]
