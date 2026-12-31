"""The detail payload of one entity node: aliases, claims, relations and the identities linked into it."""

from __future__ import annotations

from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ....models.project.knowledge_graph import (
    KnowledgeClaim,
    KnowledgeGraphAlias,
    KnowledgeGraphEdge,
    KnowledgeGraphNode,
)
from ..identity.links import LINK_KEY, LINKS_KEY
from ..row_access import RowFilter
from .provenance import CitationLookup, ProvenanceBatch
from .readable import readable_claims, readable_edges, rows_by_id
from .scope import GraphScope, basis_of, claim_conditions, edge_conditions, private_project_ids

_MAX_CLAIMS = 40
_MAX_RELATIONS = 120


async def _aliases(db: AsyncSession, node_id: str) -> list[str]:
    rows = await db.execute(select(KnowledgeGraphAlias.alias_value).where(KnowledgeGraphAlias.node_id == node_id))
    return sorted({str(alias) for alias in rows.scalars().all()})


async def _claims(
    db: AsyncSession, scope: GraphScope, node_id: str, batch: ProvenanceBatch, visible: RowFilter | None
) -> tuple[list[dict[str, Any]], int]:
    conditions = [*claim_conditions(scope), KnowledgeClaim.subject_node_id == node_id]
    readable = await readable_claims(db, conditions, visible, KnowledgeClaim.created_at.desc(), KnowledgeClaim.id)
    claims = [
        batch.add(
            {
                "claim_type": claim.claim_type,
                "statement": claim.statement,
                "valid_from_label": claim.valid_from_label,
                "valid_until_label": claim.valid_until_label,
                "basis": basis_of(claim.source_refs),
                "source_refs": list(claim.source_refs or []),
            },
            claim,
        )
        for claim in await rows_by_id(db, KnowledgeClaim, [row.id for row in readable[:_MAX_CLAIMS]])
    ]
    return claims, len(readable)


async def _relations(
    db: AsyncSession, scope: GraphScope, node_id: str, batch: ProvenanceBatch, visible: RowFilter | None
) -> tuple[list[dict[str, Any]], int]:
    conditions = [
        *edge_conditions(scope),
        or_(KnowledgeGraphEdge.source_node_id == node_id, KnowledgeGraphEdge.target_node_id == node_id),
    ]
    readable = await readable_edges(db, conditions, visible)
    edges = await rows_by_id(db, KnowledgeGraphEdge, [row.id for row in readable[:_MAX_RELATIONS]])
    peer_ids = {edge.source_node_id for edge in edges} | {edge.target_node_id for edge in edges}
    peers = {peer.id: peer for peer in await rows_by_id(db, KnowledgeGraphNode, sorted(peer_ids))}
    relations = []
    for edge in edges:
        outgoing = edge.source_node_id == node_id
        peer = peers.get(edge.target_node_id if outgoing else edge.source_node_id)
        if peer is None:
            continue
        relation = {
            "edge_type": edge.edge_type,
            "direction": "out" if outgoing else "in",
            "peer_id": peer.id,
            "peer_name": peer.display_name,
            "peer_type": peer.node_type,
            "description": (edge.description or "")[:200],
            "basis": basis_of(edge.source_refs),
            "source_refs": list(edge.source_refs or []),
        }
        relations.append(batch.add(relation, edge))
    return relations, len(readable)


async def _identity_links(
    db: AsyncSession, node: KnowledgeGraphNode, visible: RowFilter | None
) -> list[dict[str, Any]]:
    links = []
    for merged_id in (node.provenance or {}).get(LINKS_KEY, []):
        merged = await db.get(KnowledgeGraphNode, merged_id)
        if merged is not None and visible is not None and not await visible([merged]):
            continue
        journal = (merged.provenance or {}).get(LINK_KEY) if merged is not None else None
        if journal:
            links.append(
                {
                    "node_id": merged.id,
                    "display_name": merged.display_name,
                    "origin": journal["origin"],
                    "evidence": dict(journal["evidence"]),
                    "linked_at": journal["linked_at"],
                }
            )
    return links


async def get_entity_node_detail(
    db: AsyncSession,
    *,
    node_id: str,
    exclude_project_ids: frozenset[str] | None = None,
    lookup: CitationLookup | None = None,
    visible: RowFilter | None = None,
) -> dict[str, Any] | None:
    """Return entity details after applying the workspace exclusions and, with ``visible``, the viewer's source
    permissions. A denied node is reported like a missing one."""
    node = await db.get(KnowledgeGraphNode, node_id)
    if node is None or (visible is not None and not await visible([node])):
        return None
    if exclude_project_ids is None:
        exclude_project_ids = await private_project_ids(db, except_id=node.project_id)
    if node.project_id in exclude_project_ids:
        return None
    scope = GraphScope.of(node.project_id or "", exclude_project_ids, None)
    batch = ProvenanceBatch()
    claims, total_claims = await _claims(db, scope, node_id, batch, visible)
    relations, total_relations = await _relations(db, scope, node_id, batch, visible)
    detail = {
        "id": node.id,
        "node_type": node.node_type,
        "display_name": node.display_name,
        "description": node.description or "",
        "trust_level": node.trust_level,
        "status": node.status,
        "properties": dict(node.properties or {}),
        "source_refs": list(node.source_refs or []),
        "aliases": await _aliases(db, node_id),
        "claims": claims,
        "total_claims": total_claims,
        "relations": relations,
        "total_relations": total_relations,
        "identity_links": await _identity_links(db, node, visible),
    }
    batch.add(detail, node)
    await batch.attach(lookup)
    return detail
