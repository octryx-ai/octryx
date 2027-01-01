"""Export a bounded subgraph as an unsigned portable package."""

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
from ....time_utils import utc_now
from ..row_access import RowFilter, claim_filter
from .clearance import EXPORT_CONTROL, cleared
from .package import ENTITY_GRAPH_PACKAGE_FORMAT, MAX_EXPORT_NODES, _node_ref

_BATCH = 500


async def _aliases_by_node(db: AsyncSession, node_ids: list[str]) -> dict[str, list[str]]:
    aliases_by_node: dict[str, list[str]] = {}
    if node_ids:
        rows = await db.execute(
            select(KnowledgeGraphAlias.node_id, KnowledgeGraphAlias.alias_value).where(
                KnowledgeGraphAlias.node_id.in_(node_ids)
            )
        )
        for node_id, alias_value in rows.all():
            aliases_by_node.setdefault(node_id, []).append(str(alias_value))
    return aliases_by_node


def _node_payload(node: KnowledgeGraphNode, aliases: list[str]) -> dict[str, Any] | None:
    names = sorted(set(aliases))
    row = cleared({
        "node_type": node.node_type,
        "node_key": node.node_key,
        "display_name": node.display_name,
        "description": node.description or "",
        "classification": node.classification,
        "properties": dict(node.properties or {}),
        "aliases": names,
    })
    if row is None or row["node_key"] != node.node_key:
        return None
    return {
        "node_type": node.node_type,
        "node_key": node.node_key,
        # A masked name or alias would be the same identity for everyone who has one.
        "display_name": node.display_name if row["display_name"] == node.display_name else node.node_key,
        "description": row["description"],
        "classification": row["classification"],
        "properties": row["properties"],
        "aliases": [name for name, masked in zip(names, row["aliases"], strict=True) if name == masked],
        "claims": [],
    }


async def _exportable_nodes(
    db: AsyncSession, project_id: str | None, node_types: list[str] | None, limit: int, visible: RowFilter
) -> list[tuple[str, dict[str, Any]]]:
    node = KnowledgeGraphNode
    stmt = select(node).where(node.status == "active", node.project_id == project_id)
    if node_types:
        stmt = stmt.where(node.node_type.in_([str(t).strip().lower() for t in node_types]))
    stmt = stmt.order_by(node.node_type, node.node_key, node.id).limit(_BATCH)
    kept: list[tuple[str, dict[str, Any]]] = []
    offset = 0
    while len(kept) < limit:
        batch = (await db.execute(stmt.offset(offset))).scalars().all()
        readable = await visible(batch)
        aliases = await _aliases_by_node(db, [row.id for row in readable])
        payloads = ((row.id, _node_payload(row, aliases.get(row.id, []))) for row in readable)
        kept.extend((node_id, payload) for node_id, payload in payloads if payload is not None)
        if len(batch) < _BATCH:
            break
        offset += _BATCH
    return kept[:limit]


def _in_scope(column: Any, project_id: str | None) -> Any:
    # A global entity may carry rows of a Workspace; they are not part of a global package.
    return or_(column.is_(None), column == project_id) if project_id else column.is_(None)


async def _portable_claims(
    db: AsyncSession, project_id: str | None, claims: list[KnowledgeClaim], visible: RowFilter
) -> list[KnowledgeClaim]:
    node = KnowledgeGraphNode
    kept: list[KnowledgeClaim] = []
    for start in range(0, len(claims), _BATCH):
        readable = await claim_filter(db, visible)(claims[start : start + _BATCH])
        object_ids = {claim.object_node_id for claim in readable} - {None}
        stmt = select(node).where(
            node.id.in_(object_ids), node.status == "active", _in_scope(node.project_id, project_id)
        )
        objects = (await db.execute(stmt)).scalars().all() if object_ids else []
        aliases = await _aliases_by_node(db, [row.id for row in objects])
        portable = {row.id for row in objects if _node_payload(row, aliases.get(row.id, [])) is not None}
        kept += [claim for claim in readable if claim.object_node_id is None or claim.object_node_id in portable]
    return kept


async def _add_claims(
    db: AsyncSession, project_id: str | None, nodes: dict[str, dict[str, Any]], visible: RowFilter
) -> None:
    claim = KnowledgeClaim
    stmt = select(claim).where(
        claim.subject_node_id.in_(nodes), claim.status == "active", _in_scope(claim.project_id, project_id)
    )
    rows = list((await db.execute(stmt.order_by(claim.created_at, claim.id))).scalars().all())
    for row in await _portable_claims(db, project_id, rows, visible):
        fields = {
            "claim_type": row.claim_type,
            "statement": row.statement,
            "valid_from_label": row.valid_from_label,
            "valid_until_label": row.valid_until_label,
        }
        payload = cleared(fields)
        if payload is not None:
            nodes[row.subject_node_id]["claims"].append({key: payload[key] for key in fields})


async def _edges_payload(
    db: AsyncSession, project_id: str | None, nodes: dict[str, dict[str, Any]], visible: RowFilter
) -> list[dict[str, Any]]:
    edge = KnowledgeGraphEdge
    stmt = select(edge).where(
        edge.source_node_id.in_(nodes), edge.target_node_id.in_(nodes), edge.status == "active",
        _in_scope(edge.project_id, project_id),
    )
    refs = {node_id: _node_ref(node["node_type"], node["node_key"]) for node_id, node in nodes.items()}
    edges: list[dict[str, Any]] = []
    for row in await visible((await db.execute(stmt.order_by(edge.edge_type, edge.id))).scalars().all()):
        # The properties are not exported, but a label in them still decides.
        payload = cleared({
            "edge_type": row.edge_type, "description": row.description or "", "properties": dict(row.properties or {}),
        })
        if payload is not None:
            edges.append({
                "source": refs[row.source_node_id],
                "target": refs[row.target_node_id],
                "edge_type": row.edge_type,
                "description": payload["description"],
            })
    return edges


async def export_entity_graph_package(
    db: AsyncSession,
    *,
    source_instance: str,
    visible: RowFilter,
    project_id: str | None = None,
    node_types: list[str] | None = None,
    max_nodes: int = MAX_EXPORT_NODES,
) -> dict[str, Any]:
    """Build an unsigned package of the rows ``visible`` admits and the export control clears; ``project_id=None``
    exports the instance-global scope."""
    max_nodes = max(1, min(int(max_nodes or MAX_EXPORT_NODES), MAX_EXPORT_NODES))
    found = await _exportable_nodes(db, project_id or None, node_types, max_nodes + 1, visible)
    nodes = dict(found[:max_nodes])
    await _add_claims(db, project_id, nodes, visible)
    edges = await _edges_payload(db, project_id, nodes, visible)

    return {
        "format": ENTITY_GRAPH_PACKAGE_FORMAT,
        "source_instance": str(source_instance or "unknown"),
        "generated_at": utc_now().isoformat(),
        "scope": {"project_id": project_id or None, "node_types": node_types or None},
        "export_control": dict(EXPORT_CONTROL),
        # Counts what the package holds; that rows were withheld is not disclosed to its receivers.
        "counts": {"nodes": len(nodes), "edges": len(edges)},
        "truncated": len(found) > max_nodes,
        "nodes": list(nodes.values()),
        "edges": edges,
    }
