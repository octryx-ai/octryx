"""Budgeted native code graph context retrieval."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.services.code_intelligence.graph_context_selection import build_budgeted_context
from app.services.code_intelligence.graph_query_serializers import (
    missing_graph_response,
    normalize_direction,
    serialize_graph_context,
    serialize_node,
    unresolved_selection,
)
from app.services.code_intelligence.graph_query_support import (
    MAX_NODE_LIMIT,
    MAX_TRAVERSAL_DEPTH,
    load_graph_context,
    load_nodes_by_ids,
    resolve_candidates,
)
from app.services.code_intelligence.graph_walk import walk_graph
from app.services.code_intelligence.storage_repository import _serialize_repository

# Selection fields copied into the response, in response order.
_SELECTION_KEYS = (
    "context_nodes",
    "context_edges",
    "context_files",
    "relationship_map",
    "not_shown_candidates",
    "budget",
)


async def get_code_graph_context(
    *,
    db: AsyncSession | None,
    repository_id: str | None,
    cwd: Any = None,
    project_id: str | None = None,
    node_id: str | None = None,
    query: str | None = None,
    name: str | None = None,
    path: str | None = None,
    relation: str | None = None,
    direction: str = "both",
    depth: int = 2,
    max_nodes: int = 50,
    budget_chars: int = 6000,
) -> dict[str, Any]:
    del cwd
    ctx = await load_graph_context(db=db, repository_id=repository_id, project_id=project_id)
    if ctx is None:
        return missing_graph_response(repository_id=repository_id)
    matches = await resolve_candidates(db, ctx=ctx, node_id=node_id, query=query, name=name, path=path)
    if len(matches) != 1:
        return {
            **unresolved_selection(ctx, matches, MAX_NODE_LIMIT),
            "context_nodes": [],
            "context_edges": [],
            "context_files": [],
        }
    start = matches[0]
    depth_cap = max(1, min(int(depth or 2), MAX_TRAVERSAL_DEPTH))
    node_cap = max(1, min(int(max_nodes or 50), MAX_NODE_LIMIT))
    traversal_direction = normalize_direction(direction)
    walk, edge_rows = await walk_graph(
        db,
        ctx=ctx,
        start_id=start.id,
        depth_cap=depth_cap,
        node_cap=node_cap,
        direction=traversal_direction,
        relation=str(relation or "").strip(),
    )
    return await _context_payload(
        db, ctx, start, walk, edge_rows, relation, query or name or path or node_id, budget_chars
    )


async def _context_payload(db, ctx, start, walk, edge_rows, relation, selector, budget_chars):
    traversal_direction = walk.direction
    depth_cap, node_cap = walk.depth, walk.max_nodes
    # Context is a requested radius. Report deeper neighbors separately from budget cuts.
    truncated = bool(walk.reasons - {"depth_limit"})
    nodes = await load_nodes_by_ids(db, run_id=ctx.run.id, node_ids=set(walk.parents))
    selection = await build_budgeted_context(
        db,
        ctx=ctx,
        start=start,
        nodes=nodes,
        edges=list(edge_rows.values()),
        depth_by_node=walk.depths,
        query=selector,
        requested_budget_chars=int(budget_chars or 0),
    )
    return {
        "repository": _serialize_repository(ctx.repository),
        "graph": serialize_graph_context(ctx),
        "graph_backend": ctx.run.backend,
        "limits_reached": sorted(walk.reasons),
        "status": "truncated" if truncated or selection["truncated"] else "ready",
        "start_node": serialize_node(start),
        **{key: selection[key] for key in _SELECTION_KEYS},
        "truncated": bool(truncated or selection["truncated"]),
        "retrieval_provenance": selection["retrieval_provenance"],
        "filters": {"relation": relation or "", "direction": traversal_direction},
        "limits": {"depth": depth_cap, "max_nodes": node_cap},
    }
