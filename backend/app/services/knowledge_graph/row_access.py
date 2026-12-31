"""Row permissions of the graph reads. The caller injects the filter, because the evidence ledger is outside
this package."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import KnowledgeGraphNode
from ..knowledge_search_ranking import RowFilter


def _with_readable_nodes(db: AsyncSession, visible: RowFilter | None, *ends: str) -> RowFilter | None:
    if visible is None:
        return None

    async def readable(rows: Sequence[Any]) -> list[Any]:
        kept = await visible(rows)
        ids = {getattr(row, end) for row in kept for end in ends} - {None}
        if not ids:
            return []
        nodes = (await db.execute(select(KnowledgeGraphNode).where(KnowledgeGraphNode.id.in_(ids)))).scalars().all()
        allowed = {node.id for node in await visible(nodes)} | {None}
        return [row for row in kept if all(getattr(row, end) in allowed for end in ends)]

    return readable


def edge_filter(db: AsyncSession, visible: RowFilter | None) -> RowFilter | None:
    return _with_readable_nodes(db, visible, "source_node_id", "target_node_id")


def claim_filter(db: AsyncSession, visible: RowFilter | None) -> RowFilter | None:
    return _with_readable_nodes(db, visible, "subject_node_id", "object_node_id")


__all__ = ["RowFilter", "claim_filter", "edge_filter"]
