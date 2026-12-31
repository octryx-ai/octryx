"""Who sees and who controls a memory item. A personal item does not exist for anyone else; a binding never reads
memory."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ....models.project.knowledge_memory import KnowledgeMemoryItem, MemoryScope, MemoryState
from ..access.authorization import AuthorizedWorkspace
from .errors import MemoryRefusedError

RECALLABLE_STATES = (MemoryState.OBSERVED.value, MemoryState.CONFIRMED.value)
_MAX_ID_CHARS = 36


def visible_to(workspace_project_id: str, user_id: str):
    item = KnowledgeMemoryItem
    return and_(
        item.project_id == workspace_project_id,
        or_(
            item.scope == MemoryScope.WORKSPACE.value,
            and_(item.scope == MemoryScope.USER.value, item.owner_user_id == user_id),
        ),
    )


def unexpired(now: datetime):
    return or_(KnowledgeMemoryItem.expires_at.is_(None), KnowledgeMemoryItem.expires_at > now)


def recallable(now: datetime):
    item = KnowledgeMemoryItem
    return and_(item.state.in_(RECALLABLE_STATES), item.text.is_not(None), unexpired(now))


def is_expired(row: KnowledgeMemoryItem, now: datetime) -> bool:
    return row.expires_at is not None and row.expires_at <= now


def may_change(row: KnowledgeMemoryItem, authorized: AuthorizedWorkspace, user_id: str) -> bool:
    if row.scope == MemoryScope.USER.value:
        return row.owner_user_id == user_id
    return authorized.may_author


async def load_for_change(
    db: AsyncSession, *, authorized: AuthorizedWorkspace, user_id: str, memory_id: object
) -> KnowledgeMemoryItem:
    if type(memory_id) is not str or not memory_id or len(memory_id) > _MAX_ID_CHARS:
        raise MemoryRefusedError("not_found")
    row = (
        await db.execute(
            select(KnowledgeMemoryItem).where(
                KnowledgeMemoryItem.id == memory_id, visible_to(authorized.project_id, user_id)
            )
        )
    ).scalar_one_or_none()
    if row is None or row.state == MemoryState.FORGOTTEN.value:
        raise MemoryRefusedError("not_found")
    if not may_change(row, authorized, user_id):
        raise MemoryRefusedError("author_required")
    return row


__all__ = [
    "RECALLABLE_STATES",
    "is_expired",
    "load_for_change",
    "may_change",
    "recallable",
    "unexpired",
    "visible_to",
]
