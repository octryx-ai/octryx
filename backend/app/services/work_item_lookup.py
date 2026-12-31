"""Which stored Work item a key names in a Workspace, and which one an analysis session is pinned to."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import Session, WorkItem

PURPOSE_METADATA = "gateway_purpose"
PURPOSE_ANALYSIS = "work_item_analysis"
ITEM_METADATA = "analysis_work_item_id"


async def items_by_key(db: AsyncSession, workspace_id: str, key: str) -> list[WorkItem]:
    # At most two: the caller only needs to know none, exactly one or an ambiguous key.
    return list((await db.execute(select(WorkItem).where(WorkItem.project_id == workspace_id,
                                                         WorkItem.source_key == key).limit(2))).scalars().all())


def pinned_item_id(session: Session | None) -> str | None:
    metadata = session.metadata_ if session is not None and isinstance(session.metadata_, dict) else {}
    if metadata.get(PURPOSE_METADATA) != PURPOSE_ANALYSIS:
        return None
    item_id = metadata.get(ITEM_METADATA)
    return item_id if isinstance(item_id, str) and item_id else None


__all__ = ["ITEM_METADATA", "PURPOSE_ANALYSIS", "PURPOSE_METADATA", "items_by_key", "pinned_item_id"]
