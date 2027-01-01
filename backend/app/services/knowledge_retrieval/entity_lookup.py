"""Entities of the knowledge graph and their neighbours for one person. The surface passes the reader that decides which
rows this person may see."""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Iterable
from functools import partial
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import User
from ...models.project.knowledge_graph import KnowledgeGraphAlias, KnowledgeGraphNode
from ..knowledge_graph.retrieval import search_graph_nodes
from ..knowledge_graph.store import normalize_alias
from ..knowledge_graph.store.edges import active_neighbors
from ..knowledge_search_ranking import RowFilter
from ..workspace_access.memberships import get_user_project_ids

MAX_ENTITY_RESULTS = 25
MAX_NEIGHBOR_RESULTS = 50

_TRUST_NOTE = (
    "trust_level is evidence-based per node/edge: bronze = single source, "
    "silver = multi-source confirmed or review-approved, gold = curated."
)

#: Builds the row filter of one person for the given Workspaces.
RowsFor = Callable[[AsyncSession, User, Iterable[str]], RowFilter]


def _node_payload(node: KnowledgeGraphNode) -> dict[str, Any]:
    return {
        "id": node.id,
        "node_type": node.node_type,
        "node_key": node.node_key,
        "display_name": node.display_name,
        "trust_level": node.trust_level,
        "status": node.status,
        "description": (node.description or "")[:300],
        "evidence_count": len(node.source_refs or []),
    }


def _ranked_payload(node: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": node.get("id"),
        "node_type": node.get("node_type"),
        "display_name": node.get("display_name"),
        "trust_level": node.get("trust_level") or "bronze",
        "description": str(node.get("description") or "")[:300],
        "evidence_count": len(node.get("source_refs") or []),
        "score": node.get("score"),
    }


async def _readable_projects(db: AsyncSession, user: User) -> set[str]:
    # Private Workspaces only the caller's own, no admin shortcut; a ``project_id`` outside them is refused.
    return set(await get_user_project_ids(str(user.id), db))


async def _entity_search(
    db: AsyncSession, *, user: User, arguments: dict[str, Any], rows_for: RowsFor
) -> dict[str, Any]:
    project_id = str(arguments.get("project_id") or "").strip()
    readable = await _readable_projects(db, user)
    if project_id and project_id not in readable:
        return {"error": "Workspace not found or not accessible"}
    scope = [project_id] if project_id else (sorted(readable) or ["-"])  # instance-global knowledge stays in
    visible = rows_for(db, user, scope)
    query = str(arguments.get("query") or "").strip()
    node_type = str(arguments.get("node_type") or "").strip()
    limit = max(1, min(int(arguments.get("limit") or 10), MAX_ENTITY_RESULTS))
    # Ranked graph retrieval first: alias-based entity linking + embedding +
    # keyword signal — the same scorer the platform retrieval uses.
    ranked = await search_graph_nodes(
        db,
        query=query,
        project_ids=scope,
        node_types=[node_type] if node_type else None,
        limit=limit,
        alias_query=query,
        visible=visible,
    )
    if ranked:
        return {"items": [_ranked_payload(node) for node in ranked], "ranking": "graph_retrieval",
                "note": _TRUST_NOTE}
    rows = await _substring_matches(db, scope, query, node_type, visible)
    return {
        "items": [_node_payload(node) for node in rows[:limit]],
        "ranking": "substring_fallback",
        "note": _TRUST_NOTE,
    }


async def _substring_matches(
    db: AsyncSession, scope: list[str], query: str, node_type: str, visible: RowFilter
) -> list[KnowledgeGraphNode]:
    # Catches partial identifiers that no alias or embedding covers (e.g. a fragment of a repo slug).
    stmt = select(KnowledgeGraphNode).where(KnowledgeGraphNode.status == "active")
    stmt = stmt.where(or_(KnowledgeGraphNode.project_id.in_(scope), KnowledgeGraphNode.project_id.is_(None)))
    if node_type:
        stmt = stmt.where(KnowledgeGraphNode.node_type == node_type)
    if query:
        pattern = f"%{query}%"
        stmt = stmt.where(
            or_(
                KnowledgeGraphNode.display_name.ilike(pattern),
                KnowledgeGraphNode.node_key.ilike(pattern),
            )
        )
    # Filter before the limit, so denied rows do not use up the readable ones' places.
    matches = (await db.execute(stmt.order_by(KnowledgeGraphNode.updated_at.desc()))).scalars().all()
    return await visible(matches)


async def _find_node(db: AsyncSession, node_ref: str, visible: RowFilter) -> KnowledgeGraphNode | None:
    # By id, then by key or name, then by alias; an inactive or unreadable entity never shadows a readable one.
    node = KnowledgeGraphNode
    lowered = node_ref.lower()
    aliased = select(KnowledgeGraphAlias.node_id).where(
        KnowledgeGraphAlias.normalized_alias == normalize_alias(node_ref)
    )
    for condition in (
        node.id == node_ref,
        or_(func.lower(node.node_key) == lowered, func.lower(node.display_name) == lowered),
        node.id.in_(aliased),
    ):
        stmt = select(node).where(condition, node.status == "active").order_by(node.id)
        matches = (await db.execute(stmt)).scalars().all()
        if found := await visible(matches):
            return found[0]
    return None


async def _entity_neighbors(
    db: AsyncSession, *, user: User, arguments: dict[str, Any], rows_for: RowsFor
) -> dict[str, Any]:
    node_ref = str(arguments.get("node") or "").strip()
    if not node_ref:
        return {"error": "node (id, node_key, or display name) is required"}
    limit = max(1, min(int(arguments.get("limit") or 25), MAX_NEIGHBOR_RESULTS))
    visible = rows_for(db, user, await _readable_projects(db, user))
    node = await _find_node(db, node_ref, visible)
    if node is None:
        return {"error": f"Entity not found: {node_ref}"}
    relations = [
        {
            "edge_type": edge.edge_type,
            "direction": "out" if edge.source_node_id == node.id else "in",
            "trust_level": edge.trust_level,
            "evidence_count": len(edge.source_refs or []),
            "description": (edge.description or "")[:200],
            "neighbor": _node_payload(other),
        }
        for edge, other in await active_neighbors(db, node_id=node.id, limit=limit, visible=visible)
    ]
    return {"entity": _node_payload(node), "relations": relations, "relation_count": len(relations)}


def entity_tool_handlers(rows_for: RowsFor) -> dict[str, Callable[..., Awaitable[dict[str, Any]]]]:
    return {
        "entity_search": partial(_entity_search, rows_for=rows_for),
        "entity_neighbors": partial(_entity_neighbors, rows_for=rows_for),
    }


__all__ = ["RowsFor", "entity_tool_handlers"]
