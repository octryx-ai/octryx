"""The entity graph as pages: hits, evidenced relations, derived relations and claims, each on its own."""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, not_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ....models.project.knowledge_graph import KnowledgeClaim, KnowledgeGraphEdge, KnowledgeGraphNode
from ..row_access import RowFilter
from .graph import MAX_QUERY_MATCHES, query_matches
from .provenance import CitationLookup, ProvenanceBatch
from .queries import _edge_payload, _node_payload
from .readable import readable_claims, readable_edges, readable_graph, rows_by_id
from .scope import GraphScope, basis_of, claim_conditions, edge_conditions, has_evidence, node_conditions

KIND_ENTITIES = "entities"
KIND_EVIDENCED = "evidenced_relations"
KIND_DERIVED = "derived_relations"
KIND_CLAIMS = "claims"
LIST_KINDS = (KIND_ENTITIES, KIND_EVIDENCED, KIND_DERIVED, KIND_CLAIMS)
MAX_PAGE_SIZE = 200


def _claim_payload(claim: KnowledgeClaim) -> dict[str, Any]:
    return {
        "id": claim.id,
        "subject_id": claim.subject_node_id,
        "claim_type": claim.claim_type,
        "statement": claim.statement,
        "valid_from_label": claim.valid_from_label,
        "valid_until_label": claim.valid_until_label,
        "basis": basis_of(claim.source_refs),
        "source_refs": list(claim.source_refs or []),
    }


async def _entities(
    db: AsyncSession, scope: GraphScope, query: str, offset: int, size: int, visible: RowFilter | None
) -> tuple[list[dict[str, Any]], int, bool]:
    graph = await readable_graph(db, scope, visible)
    searched = bool(query.strip())
    if searched:
        ids = await query_matches(db, scope, query, limit=MAX_QUERY_MATCHES, visible=visible)
    else:
        node = KnowledgeGraphNode
        stmt = select(node.id).where(*node_conditions(scope)).order_by(func.lower(node.display_name), node.id)
        ids = [node_id for node_id in (await db.execute(stmt)).scalars().all() if node_id in graph.nodes]
    nodes = await rows_by_id(db, KnowledgeGraphNode, ids[offset : offset + size])
    items = [_node_payload(node, graph.degrees[node.id], matched=searched) for node in nodes]
    return items, len(ids), searched and len(ids) >= MAX_QUERY_MATCHES


async def _relations(
    db: AsyncSession, scope: GraphScope, kind: str, offset: int, size: int, batch: ProvenanceBatch,
    visible: RowFilter | None,
) -> tuple[list[dict[str, Any]], int]:
    evidence = has_evidence(KnowledgeGraphEdge.source_refs)
    conditions = [*edge_conditions(scope), evidence if kind == KIND_EVIDENCED else not_(evidence)]
    ids = [row.id for row in await readable_edges(db, conditions, visible)]
    edges = await rows_by_id(db, KnowledgeGraphEdge, ids[offset : offset + size])
    return [batch.add(_edge_payload(edge), edge) for edge in edges], len(ids)


async def _claims(
    db: AsyncSession, scope: GraphScope, offset: int, size: int, batch: ProvenanceBatch, visible: RowFilter | None
) -> tuple[list[dict[str, Any]], int]:
    order = (KnowledgeClaim.claim_type, KnowledgeClaim.id)
    ids = [row.id for row in await readable_claims(db, claim_conditions(scope), visible, *order)]
    claims = await rows_by_id(db, KnowledgeClaim, ids[offset : offset + size])
    return [batch.add(_claim_payload(claim), claim) for claim in claims], len(ids)


async def list_entity_graph(
    db: AsyncSession,
    *,
    kind: str,
    project_id: str = "",
    query: str = "",
    node_types: list[str] | None = None,
    page: int = 1,
    page_size: int = 50,
    exclude_project_ids: frozenset[str] = frozenset(),
    lookup: CitationLookup | None = None,
    visible: RowFilter | None = None,
) -> dict[str, Any]:
    """One page of one kind. ``query`` ranks entities only; a type filter on relations applies to both of their ends."""
    if kind not in LIST_KINDS:
        raise ValueError(f"Unknown entity graph list '{kind}'; expected one of {', '.join(LIST_KINDS)}")
    if query.strip() and kind != KIND_ENTITIES:
        raise ValueError("Only the entities list takes a query")
    page, size = max(1, int(page)), max(1, min(int(page_size), MAX_PAGE_SIZE))
    offset = (page - 1) * size
    scope = GraphScope.of(project_id, exclude_project_ids, node_types)
    capped = False
    batch = ProvenanceBatch()
    if kind == KIND_ENTITIES:
        items, total, capped = await _entities(db, scope, query, offset, size, visible)
    elif kind == KIND_CLAIMS:
        items, total = await _claims(db, scope, offset, size, batch, visible)
    else:
        items, total = await _relations(db, scope, kind, offset, size, batch, visible)
    await batch.attach(lookup)
    return {
        "kind": kind,
        "items": items,
        "page": page,
        "page_size": size,
        "total": total,
        "total_is_capped": capped,
        "has_more": offset + size < total,
    }
