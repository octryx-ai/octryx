"""The graph rows one viewer may read, selected without their content: budgets, degrees and totals work on these, so a
denied row neither shows up nor counts. Without a filter the Workspace scope alone applies."""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from functools import cached_property
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ....models.project.knowledge_graph import KnowledgeClaim, KnowledgeGraphEdge, KnowledgeGraphNode
from ..row_access import RowFilter
from .scope import GraphScope, edge_conditions, node_conditions


def _columns(model: Any, *extra: Any) -> tuple[Any, ...]:
    return (model.id, model.project_id, model.source_refs, *extra)


async def _with_readable_ends(
    db: AsyncSession, rows: list[Any], conditions: list[Any], ends: tuple[Any, Any], visible: RowFilter
) -> list[Any]:
    # A subquery instead of an id list: the ends of a whole graph exceed the bind limit of the databases.
    named = or_(*(KnowledgeGraphNode.id.in_(select(end).where(*conditions)) for end in ends))
    nodes = (await db.execute(select(*_columns(KnowledgeGraphNode)).where(named))).all()
    allowed = {node.id for node in await visible(nodes)} | {None}
    return [row for row in rows if all(getattr(row, end.key) in allowed for end in ends)]


async def readable_edges(db: AsyncSession, conditions: list[Any], visible: RowFilter | None) -> list[Any]:
    edge = KnowledgeGraphEdge
    ends = (edge.source_node_id, edge.target_node_id)
    stmt = select(*_columns(edge, *ends)).where(*conditions).order_by(edge.edge_type, edge.id)
    rows = list((await db.execute(stmt)).all())
    if visible is None:
        return rows
    return await _with_readable_ends(db, await visible(rows), conditions, ends, visible)


async def readable_claims(
    db: AsyncSession, conditions: list[Any], visible: RowFilter | None, *order: Any
) -> list[Any]:
    claim = KnowledgeClaim
    ends = (claim.subject_node_id, claim.object_node_id)
    stmt = select(*_columns(claim, *ends)).where(*conditions).order_by(*order)
    rows = list((await db.execute(stmt)).all())
    if visible is None:
        return rows
    return await _with_readable_ends(db, await visible(rows), conditions, ends, visible)


async def rows_by_id(db: AsyncSession, model: Any, ids: Sequence[str]) -> list[Any]:
    if not ids:
        return []
    by_id = {row.id: row for row in (await db.execute(select(model).where(model.id.in_(ids)))).scalars().all()}
    return [by_id[row_id] for row_id in ids if row_id in by_id]


@dataclass(frozen=True)
class ReadableGraph:

    nodes: dict[str, Any]
    edges: list[Any]
    denied_node_ids: frozenset[str]

    @cached_property
    def degrees(self) -> Counter[str]:
        return Counter(node_id for edge in self.edges for node_id in (edge.source_node_id, edge.target_node_id))

    @cached_property
    def _adjacent(self) -> dict[str, set[str]]:
        adjacent: dict[str, set[str]] = defaultdict(set)
        for edge in self.edges:
            adjacent[edge.source_node_id].add(edge.target_node_id)
            adjacent[edge.target_node_id].add(edge.source_node_id)
        return adjacent

    def neighbours(self, node_ids: set[str]) -> set[str]:
        return {other for node_id in node_ids for other in self._adjacent.get(node_id, ())} - node_ids

    def of_types(self, node_types: Sequence[str]) -> list[str]:
        return [node_id for node_id, node in self.nodes.items() if not node_types or node.node_type in node_types]


async def readable_graph(db: AsyncSession, scope: GraphScope, visible: RowFilter | None) -> ReadableGraph:
    scope = scope.untyped()
    node = KnowledgeGraphNode
    rows = (await db.execute(select(*_columns(node, node.node_type)).where(*node_conditions(scope)))).all()
    kept = rows if visible is None else await visible(rows)
    nodes = {row.id: row for row in kept}
    edges = await readable_edges(db, edge_conditions(scope), visible)
    return ReadableGraph(nodes, edges, frozenset(row.id for row in rows if row.id not in nodes))


__all__ = ["ReadableGraph", "readable_claims", "readable_edges", "readable_graph", "rows_by_id"]
