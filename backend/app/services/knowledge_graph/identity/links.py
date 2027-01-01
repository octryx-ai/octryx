"""The identity link journal: which node was linked into which, on what evidence, and what the link changed."""

from __future__ import annotations

from collections.abc import Iterable
from copy import deepcopy
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ....models import KnowledgeClaim, KnowledgeGraphEdge, KnowledgeGraphNode
from ...knowledge_trust import LAYER_BRONZE, LAYER_SILVER, evidence_trust_level

LINK_KEY = "identity_link"
LINKS_KEY = "identity_links"
SEPARATIONS_KEY = "identity_separations"
HISTORY_KEY = "identity_history"

ORIGIN_AUTOMATIC = "automatic"
ORIGIN_REVIEWED = "reviewed"

STATUS_ACTIVE = "active"
STATUS_MERGED = "merged"

EdgeKey = tuple[str | None, str, str, str]


class IdentityLinkError(ValueError):
    """An identity link that may not be applied or undone in the current state."""


def read_provenance(node: KnowledgeGraphNode, key: str, default: Any = None) -> Any:
    return deepcopy((node.provenance or {}).get(key, default))


def write_provenance(node: KnowledgeGraphNode, key: str, value: Any) -> None:
    provenance = {name: item for name, item in (node.provenance or {}).items() if name != key}
    if value:
        provenance[key] = value
    node.provenance = provenance


def are_separated(first: KnowledgeGraphNode, second: KnowledgeGraphNode) -> bool:
    """Whether a correction recorded that the two nodes are different identities."""
    return second.id in (first.provenance or {}).get(SEPARATIONS_KEY, []) or first.id in (
        second.provenance or {}
    ).get(SEPARATIONS_KEY, [])


def set_separation(first: KnowledgeGraphNode, second: KnowledgeGraphNode, *, separated: bool) -> None:
    for node, other in ((first, second), (second, first)):
        ids = set(read_provenance(node, SEPARATIONS_KEY, []))
        ids = ids | {other.id} if separated else ids - {other.id}
        write_provenance(node, SEPARATIONS_KEY, sorted(ids))


async def current_node(db: AsyncSession, node: KnowledgeGraphNode | None) -> KnowledgeGraphNode | None:
    """Follow identity links from a merged node to the node that represents it now."""
    seen: set[str] = set()
    while node is not None and node.status == STATUS_MERGED and node.id not in seen:
        seen.add(node.id)
        target = (node.properties or {}).get("merged_into")
        node = await db.get(KnowledgeGraphNode, target) if target else None
    return node


async def edges_of(db: AsyncSession, node_id: str) -> list[KnowledgeGraphEdge]:
    stmt = select(KnowledgeGraphEdge).where(
        or_(KnowledgeGraphEdge.source_node_id == node_id, KnowledgeGraphEdge.target_node_id == node_id)
    )
    return list((await db.execute(stmt.order_by(KnowledgeGraphEdge.id))).scalars().all())


async def claims_of(db: AsyncSession, node_id: str) -> list[KnowledgeClaim]:
    stmt = select(KnowledgeClaim).where(
        or_(KnowledgeClaim.subject_node_id == node_id, KnowledgeClaim.object_node_id == node_id)
    )
    return list((await db.execute(stmt.order_by(KnowledgeClaim.id))).scalars().all())


def edge_key(edge: KnowledgeGraphEdge, source: str | None = None, target: str | None = None) -> EdgeKey:
    return edge.project_id, edge.edge_type, source or edge.source_node_id, target or edge.target_node_id


def touching_sides(row: Any, node_id: str, sides: tuple[str, str]) -> list[str]:
    return [side for side in sides if getattr(row, f"{side}_node_id") == node_id]


def snapshot_edge(edge: KnowledgeGraphEdge) -> dict[str, Any]:
    row = {column.key: deepcopy(getattr(edge, column.key)) for column in KnowledgeGraphEdge.__table__.columns}
    return {key: value.isoformat() if isinstance(value, datetime) else value for key, value in row.items()}


def edge_from_snapshot(row: dict[str, Any]) -> KnowledgeGraphEdge:
    values = deepcopy(row)
    for column in KnowledgeGraphEdge.__table__.columns:
        if isinstance(column.type, DateTime) and values.get(column.key):
            values[column.key] = datetime.fromisoformat(values[column.key])
    return KnowledgeGraphEdge(**values)


def add_refs(row: Any, refs: Iterable[str]) -> list[str]:
    current = set(row.source_refs or [])
    added = sorted(set(refs) - current)
    if added:
        row.source_refs = sorted(current | set(added))
    return added


def trust_without_link(current: str, before: str, refs: Iterable[str]) -> str:
    if current == LAYER_SILVER and before == LAYER_BRONZE:
        return evidence_trust_level(before, list(refs))
    return current


async def attribute_source(
    db: AsyncSession,
    node: KnowledgeGraphNode,
    *,
    matched_alias: str,
    source_ref: str | None,
    introduced: Iterable[str] = (),
) -> None:
    """Record for each link of ``node`` which identity a source named, by the alias that resolved it."""
    for merged_id in (node.provenance or {}).get(LINKS_KEY, []):
        merged = await db.get(KnowledgeGraphNode, merged_id)
        journal = read_provenance(merged, LINK_KEY) if merged is not None else None
        if not journal:
            continue
        side = "merged" if matched_alias in journal["aliases"] else "kept"
        if source_ref:
            journal["attributed"][side] = sorted({*journal["attributed"][side], source_ref})
        if side == "merged":
            journal["aliases"] = sorted({*journal["aliases"], *introduced})
        write_provenance(merged, LINK_KEY, journal)
    await db.flush()
