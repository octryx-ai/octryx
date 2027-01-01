"""The bounded subgraph payload in its three entry modes (skeleton, query, focus)."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ....models.project.knowledge_graph import KnowledgeGraphEdge, KnowledgeGraphNode
from ..retrieval import search_graph_nodes
from ..row_access import RowFilter
from .provenance import CitationLookup, ProvenanceBatch
from .queries import _edge_payload, _edges_between, _node_payload, _scoped_totals
from .readable import ReadableGraph, readable_graph, rows_by_id
from .scope import BASIS_DERIVED, BASIS_EVIDENCED, GraphScope, basis_of, searchable_project_ids

MAX_NODES = 400
# Upper bound on matched seeds of one query (the retrieval's own maximum).
MAX_QUERY_MATCHES = 100


@dataclass(frozen=True)
class _Seeds:

    ids: list[str]
    truncated: bool
    match_ids: list[str] | None = None


def _focus_seeds(graph: ReadableGraph, focus_node_id: str, max_nodes: int) -> _Seeds:
    # A focus shows the surroundings of every type; only the Workspace scope and the viewer's permissions apply.
    if focus_node_id not in graph.nodes:
        return _Seeds([], False)
    # Ring-by-ring BFS: the full direct neighborhood first, then
    # neighbors-of-neighbors until the node budget is used — a focus
    # on a sparsely connected node still shows its surroundings.
    ids = [focus_node_id]
    seen = {focus_node_id}
    frontier = {focus_node_id}
    while frontier:
        room = max_nodes - len(ids)
        ring = sorted(graph.neighbours(frontier) - seen)
        ids += ring[:room]
        if len(ring) > room:
            return _Seeds(ids, True)
        frontier = set(ring)
        seen |= frontier
    return _Seeds(ids, False)


async def query_matches(
    db: AsyncSession, scope: GraphScope, query: str, *, limit: int, visible: RowFilter | None = None
) -> list[str]:
    hits = await search_graph_nodes(
        db,
        query=query,
        project_ids=await searchable_project_ids(db, scope),
        node_types=list(scope.node_types) or None,
        limit=min(MAX_QUERY_MATCHES, limit),
        matches_only=True,
        visible=visible,
    )
    return [hit["id"] for hit in hits]


async def _query_seeds(
    db: AsyncSession, scope: GraphScope, graph: ReadableGraph, query: str, max_nodes: int, visible: RowFilter | None
) -> _Seeds:
    limit = min(MAX_QUERY_MATCHES, max_nodes)
    match_ids = await query_matches(db, scope, query, limit=limit, visible=visible)
    room = max_nodes - len(match_ids)
    ring = sorted(graph.neighbours(set(match_ids)).intersection(graph.of_types(scope.node_types)))
    # Matches first, so the node budget never drops a match in favour of a neighbour.
    return _Seeds([*match_ids, *ring[:room]], len(ring) > room or len(match_ids) >= limit, match_ids)


def _skeleton_seeds(scope: GraphScope, graph: ReadableGraph, max_nodes: int) -> _Seeds:
    ranked = sorted(graph.of_types(scope.node_types), key=lambda node_id: (-graph.degrees[node_id], node_id))
    return _Seeds(ranked[:max_nodes], len(ranked) > max_nodes)


async def _seeds(
    db: AsyncSession, scope: GraphScope, graph: ReadableGraph, *, query: str, focus_node_id: str, max_nodes: int,
    visible: RowFilter | None,
) -> _Seeds:
    if focus_node_id:
        return _focus_seeds(graph, focus_node_id, max_nodes)
    if query.strip():
        return await _query_seeds(db, scope, graph, query, max_nodes, visible)
    return _skeleton_seeds(scope, graph, max_nodes)


def _type_counts(nodes: list[KnowledgeGraphNode], edges: list[KnowledgeGraphEdge]) -> dict[str, dict[str, int]]:
    type_counts: dict[str, int] = defaultdict(int)
    for node in nodes:
        type_counts[node.node_type] += 1
    edge_type_counts: dict[str, int] = defaultdict(int)
    for edge in edges:
        edge_type_counts[edge.edge_type] += 1
    return {
        "node_types": dict(sorted(type_counts.items(), key=lambda kv: -kv[1])),
        "edge_types": dict(sorted(edge_type_counts.items(), key=lambda kv: -kv[1])),
    }


async def build_entity_graph(
    db: AsyncSession,
    *,
    project_id: str = "",
    query: str = "",
    node_types: list[str] | None = None,
    focus_node_id: str = "",
    max_nodes: int = 150,
    exclude_project_ids: frozenset[str] = frozenset(),
    lookup: CitationLookup | None = None,
    visible: RowFilter | None = None,
) -> dict[str, Any]:
    """Apply source permissions before traversal, limits and counts. Verify citations separately."""
    max_nodes = max(10, min(int(max_nodes or 150), MAX_NODES))
    scope = GraphScope.of(project_id, exclude_project_ids, node_types)
    graph = await readable_graph(db, scope, visible)
    seeds = await _seeds(
        db, scope, graph, query=query, focus_node_id=focus_node_id, max_nodes=max_nodes, visible=visible
    )
    nodes = await rows_by_id(db, KnowledgeGraphNode, [node_id for node_id in seeds.ids if node_id in graph.nodes])
    node_ids = {node.id for node in nodes}
    edges = await _edges_between(db, graph, node_ids)
    batch = ProvenanceBatch()
    edge_payloads = [batch.add(_edge_payload(edge), edge) for edge in edges]
    await batch.attach(lookup)
    evidenced = sum(basis_of(edge.source_refs) == BASIS_EVIDENCED for edge in edges)
    has_query = seeds.match_ids is not None
    matched = set(seeds.match_ids or ())
    shown_matches = [node.id for node in nodes if node.id in matched]

    return {
        "nodes": [_node_payload(node, graph.degrees[node.id], matched=node.id in matched) for node in nodes],
        "edges": edge_payloads,
        # ``None`` without a query; a list (possibly empty) when a query was given.
        "match_ids": shown_matches if has_query else None,
        "stats": {
            "shown_nodes": len(nodes),
            "shown_edges": len(edges),
            "shown_edges_by_basis": {BASIS_EVIDENCED: evidenced, BASIS_DERIVED: len(edges) - evidenced},
            "matched_nodes": len(shown_matches) if has_query else None,
            "match_limit": MAX_QUERY_MATCHES,
            "truncated": seeds.truncated,
            "scope": "project" if project_id else "instance",
            **await _scoped_totals(db, scope, graph, visible),
            **_type_counts(nodes, edges),
        },
    }
