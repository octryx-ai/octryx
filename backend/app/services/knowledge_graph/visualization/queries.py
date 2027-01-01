"""Scoped totals and payload shapes of the entity graph."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ....models.project.knowledge_graph import KnowledgeCommunity, KnowledgeGraphEdge, KnowledgeGraphNode
from ..row_access import RowFilter
from .readable import ReadableGraph, readable_claims
from .scope import ACTIVE, BASIS_EVIDENCED, GraphScope, basis_of, claim_conditions, in_projects


def _node_payload(node: KnowledgeGraphNode, degree: int, *, matched: bool = False) -> dict[str, Any]:
    return {
        "id": node.id,
        "node_type": node.node_type,
        "display_name": node.display_name,
        "description": (node.description or "")[:400],
        "degree": degree,
        "trust_level": node.trust_level,
        "matched": matched,
    }


def _edge_payload(edge: KnowledgeGraphEdge) -> dict[str, Any]:
    return {
        "id": edge.id,
        "source": edge.source_node_id,
        "target": edge.target_node_id,
        "edge_type": edge.edge_type,
        "trust_level": edge.trust_level,
        "description": (edge.description or "")[:200],
        "basis": basis_of(edge.source_refs),
        "source_refs": list(edge.source_refs or []),
    }


async def _community_count(db: AsyncSession, scope: GraphScope, denied: frozenset[str]) -> int:
    stmt = select(KnowledgeCommunity.member_node_ids).where(KnowledgeCommunity.status == ACTIVE)
    in_scope = in_projects(KnowledgeCommunity.project_id, scope)
    if in_scope is not True:
        stmt = stmt.where(in_scope)
    # A community report merges the text of its members: one denied member withholds it.
    return sum(denied.isdisjoint(members or ()) for members in (await db.execute(stmt)).scalars().all())


async def _scoped_totals(
    db: AsyncSession, scope: GraphScope, graph: ReadableGraph, visible: RowFilter | None
) -> dict[str, int]:
    scope = scope.untyped()
    evidenced = sum(basis_of(edge.source_refs) == BASIS_EVIDENCED for edge in graph.edges)
    return {
        "total_nodes": len(graph.nodes),
        "total_edges": len(graph.edges),
        "total_evidenced_edges": evidenced,
        "total_derived_edges": len(graph.edges) - evidenced,
        "total_claims": len(await readable_claims(db, claim_conditions(scope), visible)),
        "total_communities": await _community_count(db, scope, graph.denied_node_ids),
    }


async def _edges_between(db: AsyncSession, graph: ReadableGraph, node_ids: set[str]) -> list[KnowledgeGraphEdge]:
    if not node_ids:
        return []
    readable = {edge.id for edge in graph.edges}
    stmt = select(KnowledgeGraphEdge).where(
        KnowledgeGraphEdge.source_node_id.in_(node_ids), KnowledgeGraphEdge.target_node_id.in_(node_ids)
    )
    edges = (await db.execute(stmt.order_by(KnowledgeGraphEdge.id))).scalars().all()
    return [edge for edge in edges if edge.id in readable]
