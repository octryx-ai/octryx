"""DB-backed analytics helpers for the native code graph."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from octryx_code_intelligence.traversal import test_candidates
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import CodeGraphEdge, CodeGraphNode
from app.services.code_intelligence.graph_analytics_counts import (
    _count_by_edge_field,
    _count_by_node_field,
    _rank_nodes_by_degree,
)
from app.services.code_intelligence.graph_query_serializers import (
    missing_graph_response,
    normalize_direction,
    serialize_edge,
    serialize_graph_context,
    serialize_node,
    unresolved_selection,
)
from app.services.code_intelligence.graph_query_support import (
    MAX_NODE_LIMIT,
    MAX_TRAVERSAL_DEPTH,
    load_edges,
    load_graph_context,
    load_nodes_by_ids,
    resolve_candidates,
)
from app.services.code_intelligence.graph_walk import file_declarations, walk_graph
from app.services.code_intelligence.resource_diagnostics import run_resource_diagnostics
from app.services.code_intelligence.storage_repository import _serialize_repository


async def get_code_graph_stats(
    *,
    db: AsyncSession | None,
    repository_id: str | None,
    cwd: Any = None,
    project_id: str | None = None,
    limit: int = 10,
) -> dict[str, Any]:
    del cwd
    ctx = await load_graph_context(
        db=db,
        repository_id=repository_id,
        project_id=project_id,
    )
    if ctx is None:
        return missing_graph_response(repository_id=repository_id)
    row_limit = _bounded_limit(limit, default=10)
    node_types = await _count_by_node_field(db, run_id=ctx.run.id, field=CodeGraphNode.node_type)
    node_confidences = await _count_by_node_field(db, run_id=ctx.run.id, field=CodeGraphNode.confidence)
    relations = await _count_by_edge_field(db, run_id=ctx.run.id, field=CodeGraphEdge.relation)
    edge_confidences = await _count_by_edge_field(db, run_id=ctx.run.id, field=CodeGraphEdge.confidence)
    god_nodes = await _rank_nodes_by_degree(db, run_id=ctx.run.id, limit=row_limit)
    return {
        "repository": _serialize_repository(ctx.repository),
        "graph": serialize_graph_context(ctx),
        "graph_backend": ctx.run.backend,
        "status": "ready",
        "stats": {
            "node_count": int(ctx.run.node_count or 0),
            "edge_count": int(ctx.run.edge_count or 0),
            "file_count": int(ctx.run.file_count or 0),
            "unresolved_reference_count": int(ctx.run.unresolved_reference_count or 0),
        },
        "resource_diagnostics": run_resource_diagnostics(ctx.run),
        "node_types": node_types,
        "node_confidences": node_confidences,
        "relations": relations,
        "edge_confidences": edge_confidences,
        "top_degree_nodes": god_nodes,
        "limits": {"top_nodes": row_limit},
    }


async def get_code_graph_god_nodes(
    *,
    db: AsyncSession | None,
    repository_id: str | None,
    cwd: Any = None,
    project_id: str | None = None,
    relation: str | None = None,
    node_type: str | None = None,
    limit: int = 10,
) -> dict[str, Any]:
    del cwd
    ctx = await load_graph_context(
        db=db,
        repository_id=repository_id,
        project_id=project_id,
    )
    if ctx is None:
        return missing_graph_response(repository_id=repository_id)
    row_limit = _bounded_limit(limit, default=10)
    nodes = await _rank_nodes_by_degree(
        db,
        run_id=ctx.run.id,
        relation=str(relation or "").strip() or None,
        node_type=str(node_type or "").strip() or None,
        limit=row_limit,
    )
    return {
        "repository": _serialize_repository(ctx.repository),
        "graph": serialize_graph_context(ctx),
        "graph_backend": ctx.run.backend,
        "status": "ready",
        "nodes": nodes,
        "count": len(nodes),
        "filters": {
            "relation": relation or "",
            "node_type": node_type or "",
        },
        "limits": {"limit": row_limit},
    }


async def get_code_graph_affected(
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
    direction: str = "incoming",
    depth: int = 2,
    max_nodes: int = 50,
) -> dict[str, Any]:
    del cwd
    ctx = await load_graph_context(db=db, repository_id=repository_id, project_id=project_id)
    if ctx is None:
        return missing_graph_response(repository_id=repository_id)
    matches = await resolve_candidates(db, ctx=ctx, node_id=node_id, query=query, name=name, path=path)
    if len(matches) != 1:
        return {**unresolved_selection(ctx, matches, MAX_NODE_LIMIT), "affected_files": [], "affected_nodes": []}
    start = matches[0]
    depth_cap = max(1, min(int(depth or 2), MAX_TRAVERSAL_DEPTH))
    node_cap = max(1, min(int(max_nodes or 50), MAX_NODE_LIMIT))
    traversal_direction = normalize_direction(direction or "incoming")
    wanted = str(relation or "").strip()
    declarations = []
    if start.node_type == "file" and not node_id:
        declarations = await file_declarations(
            db, ctx=ctx, path=start.path, direction=traversal_direction, relation=wanted, limit=node_cap
        )
    walk, _ = await walk_graph(
        db,
        ctx=ctx,
        start_id=start.id,
        declarations=declarations,
        depth_cap=depth_cap,
        node_cap=node_cap,
        direction=traversal_direction,
        relation=wanted,
        other_files_first=True,
    )
    return await _impact_payload(db, ctx, start, walk, relation)


async def _impact_payload(db, ctx, start, walk, relation):
    traversal_direction = walk.direction
    depth_cap, node_cap = walk.depth, walk.max_nodes
    nodes = await load_nodes_by_ids(db, run_id=ctx.run.id, node_ids=set(walk.parents) - {start.id})
    by_id = {n.id: serialize_node(n) for n in [start, *nodes]}
    paths = walk.paths(by_id)
    seeds = {key for key, parent in walk.parents.items() if parent is None}
    affected = {item["node_id"] for item in paths}
    accepted = seeds | affected
    nodes = [n for n in nodes if n.id in affected]
    tests = await load_edges(db, ctx=ctx, node_ids=accepted, direction="outgoing", relation="tested_by", limit=51)
    if len(tests) > 50:
        walk.reasons.add("test_limit")
    test_ids = {e.target_node_id for e in tests[:50]}
    by_id.update({n.id: serialize_node(n) for n in await load_nodes_by_ids(db, run_id=ctx.run.id, node_ids=test_ids)})
    if test_ids - by_id.keys():
        walk.reasons.add("missing_endpoint")
    truncated = bool(walk.reasons)
    return {
        "repository": _serialize_repository(ctx.repository),
        "graph": serialize_graph_context(ctx),
        "graph_backend": ctx.run.backend,
        "status": "truncated" if truncated else "ready",
        "start_node": serialize_node(start),
        "seed_ids": sorted(seeds),
        "seed_nodes": [by_id[key] for key in sorted(seeds) if key in by_id],
        "affected_nodes": [serialize_node(node) for node in nodes],
        # A file is not its own dependent. Its internal evidence stays in the nodes and paths.
        "affected_files": _affected_files([n for n in nodes if start.node_type != "file" or n.path != start.path]),
        "edges": [
            e for e in walk.edges.values() if e["source_node_id"] in accepted and e["target_node_id"] in accepted
        ],
        "paths": paths,
        "limits_reached": sorted(walk.reasons),
        "warnings": _impact_warnings(ctx, start, nodes),
        "coverage": {
            "unresolved_references": int(ctx.run.unresolved_reference_count or 0),
            "resource_diagnostics": run_resource_diagnostics(ctx.run),
            "scope": "indexed_static_dependencies",
        },
        "test_candidates": test_candidates(by_id, accepted, [serialize_edge(e) for e in tests[:50]]),
        "truncated": truncated,
        "semantics": _affected_semantics(traversal_direction),
        "filters": {"relation": relation or "", "direction": traversal_direction},
        "limits": {"depth": depth_cap, "max_nodes": node_cap},
    }


def _impact_warnings(ctx, start, nodes):
    graph = serialize_graph_context(ctx)
    warnings = []
    if graph["is_stale"] or graph["staleness_state"] == "stale" or any(n.is_stale for n in [start, *nodes]):
        warnings.append("stale_graph")
    if ctx.run.unresolved_reference_count:
        warnings.append("unresolved_references")
    if any(run_resource_diagnostics(ctx.run).values()):
        warnings.append("incomplete_resource_resolution")
    if not ctx.run.commit_hash:
        warnings.append("unknown_revision")
    return warnings


def _affected_files(nodes: list[CodeGraphNode]) -> list[dict[str, Any]]:
    by_path: dict[str, list[CodeGraphNode]] = defaultdict(list)
    for node in nodes:
        if node.path:
            by_path[node.path].append(node)
    return [
        {
            "path": path,
            "node_count": len(path_nodes),
            "nodes": [
                {
                    "id": node.id,
                    "name": node.name,
                    "node_type": node.node_type,
                    "line_start": node.line_start,
                }
                for node in path_nodes
            ],
        }
        for path, path_nodes in sorted(by_path.items())
    ]


def _affected_semantics(direction: str) -> str:
    if direction == "incoming":
        return "dependents_that_may_be_affected_by_start_changes"
    if direction == "outgoing":
        return "dependencies_used_by_the_start_node"
    return "bidirectional_related_nodes"


def _bounded_limit(value: int, *, default: int) -> int:
    return max(1, min(int(value or default), MAX_NODE_LIMIT))
