"""Bounded reads of one published graph run into a revision-bound SDK snapshot."""

from __future__ import annotations

import asyncio
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from octryx_code_intelligence import Snapshot, Walk
from sqlalchemy import case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import CodeGraphEdge, CodeGraphNode
from app.services.code_intelligence.workspace_scope import RepositoryGraph, WorkspaceScope, scoped_rows

_ID_BATCH = 500
_FOCUS_PAGE = 2000
# The node field the SDK contract resolver reads. An index run stores it in the node metadata.
_EVIDENCE = "http_contracts"


@dataclass(frozen=True)
class SnapshotLimits:
    nodes: int = 5000
    edges: int = 20_000

    def __post_init__(self) -> None:
        if not (1 <= self.nodes <= 10_000 and 1 <= self.edges <= 50_000):
            raise ValueError("snapshot limits out of bounds")


# A graph over its limits is read around the nodes an analysis starts from first.
@dataclass(frozen=True)
class Focus:
    node_ids: tuple[str, ...]
    depth: int = 3


@dataclass(frozen=True)
class LoadedSnapshot:
    snapshot: Snapshot
    node_ids: frozenset[str]
    edge_count: int
    omitted_nodes: int
    omitted_edges: int
    limits_reached: tuple[str, ...]


async def load_snapshot(
    db: AsyncSession,
    scope: WorkspaceScope,
    graph: RepositoryGraph,
    *,
    limits: SnapshotLimits,
    focus: Focus | None = None,
) -> LoadedSnapshot:
    reasons: set[str] = set()
    rows = await _node_page(db, scope, graph, limit=limits.nodes + 1)
    complete = len(rows) <= limits.nodes
    edges = await _edge_page(db, scope, graph, limit=limits.edges + 1) if complete else []
    near: list[dict] = []
    if focus and focus.node_ids and (not complete or len(edges) > limits.edges):
        near_ids, near = await _neighbourhood(db, scope, graph, focus, limits, reasons)
        rows = [*await _nodes_by_id(db, scope, graph, near_ids), *rows]
    unique = {row["id"]: row for row in rows}
    nodes = {key: unique[key] for key in list(unique)[: limits.nodes]}
    if not complete:
        reasons.add("node_limit")
        edges = await _edges_into(db, scope, graph, nodes, limit=limits.edges + 1)
    merged = {row["id"]: row for row in [*near, *edges]}
    if len(merged) > limits.edges:
        reasons.add("edge_limit")
    kept = list(merged.values())[: limits.edges]
    usable_nodes = {key: row for key, row in nodes.items() if _canonical(row["path"])}
    usable_edges = [
        row for row in kept if row["source_node_id"] in usable_nodes and row["target_node_id"] in usable_nodes
    ]
    omitted_nodes = await _unusable_count(db, scope, graph) + len(nodes) - len(usable_nodes)
    omitted_edges = len(kept) - len(usable_edges)
    checks = {
        "nodes_omitted": omitted_nodes,
        "edges_omitted": omitted_edges,
        "graph_rows_missing": graph.recorded.get("nodes") and not rows and not omitted_nodes,
    }
    warnings = [*graph.warnings, *sorted(reasons), *(code for code, applies in checks.items() if applies)]
    snapshot = await asyncio.to_thread(
        Snapshot, graph.repository_id, graph.revision, usable_nodes.values(), usable_edges, warnings
    )
    return LoadedSnapshot(
        snapshot, frozenset(usable_nodes), len(usable_edges), omitted_nodes, omitted_edges, tuple(sorted(reasons))
    )


async def nodes_at_paths(
    db: AsyncSession, scope: WorkspaceScope, graph: RepositoryGraph, paths: Iterable[str], *, limit: int
) -> list[str]:
    node = CodeGraphNode
    wanted = sorted(set(paths))[:_ID_BATCH]
    if not wanted:
        return []
    statement = scoped_rows(select(node.id), node, scope, [graph]).where(
        node.is_stale.is_(False), node.path.in_(wanted)
    )
    return list(await db.scalars(statement.order_by(node.path, node.id).limit(limit)))


async def _neighbourhood(db, scope, graph, focus, limits, reasons) -> tuple[list[str], list[dict]]:
    walk = Walk(focus.node_ids, depth=focus.depth, max_nodes=limits.nodes)
    while walk.frontier:
        frontier = sorted(walk.frontier)
        page: list[dict] = []
        for start in range(0, len(frontier), _ID_BATCH):
            batch = CodeGraphEdge.target_node_id.in_(frontier[start : start + _ID_BATCH])
            page += await _edge_page(db, scope, graph, batch, limit=_FOCUS_PAGE + 1 - len(page))
            if len(page) > _FOCUS_PAGE:
                break
        walk.advance(page[:_FOCUS_PAGE], more=len(page) > _FOCUS_PAGE)
    reasons.update(walk.reasons & {"edge_limit", "node_limit", "seed_limit"})
    edges = {key: dict(row) for key, row in walk.edges.items()}
    reached = list(walk.parents)
    for start in range(0, len(reached), _ID_BATCH):
        tests = await _edge_page(
            db,
            scope,
            graph,
            CodeGraphEdge.source_node_id.in_(reached[start : start + _ID_BATCH]),
            CodeGraphEdge.relation == "tested_by",
            limit=_FOCUS_PAGE + 1,
        )
        if len(tests) > _FOCUS_PAGE:
            reasons.add("test_limit")
        edges.update({row["id"]: row for row in tests[:_FOCUS_PAGE]})
    targets = [row["target_node_id"] for row in edges.values() if row["relation"] == "tested_by"]
    return list(dict.fromkeys([*reached, *targets])), list(edges.values())


async def _node_page(db, scope, graph, *conditions, limit: int) -> list[dict]:
    node = CodeGraphNode
    columns = (
        node.id, node.external_id, node.node_type, node.name, node.language, node.path,
        node.line_start, node.line_end, node.confidence,
        node.node_metadata["qualified_name"].as_string().label("qualified_name"),
        node.node_metadata["route_path"].as_string().label("route_path"),
        node.node_metadata[_EVIDENCE].label(_EVIDENCE),
    )
    statement = scoped_rows(select(*columns), node, scope, [graph]).where(
        node.is_stale.is_(False), node.path.is_not(None), node.path != "", *conditions
    )
    rows = await db.execute(statement.order_by(node.path, node.id).limit(limit))
    return [_node_row(row) for row in rows.mappings()]


async def _nodes_by_id(db, scope, graph, ids: Iterable[str]) -> list[dict]:
    keys = list(ids)
    found: dict[str, dict] = {}
    for start in range(0, len(keys), _ID_BATCH):
        batch = keys[start : start + _ID_BATCH]
        rows = await _node_page(db, scope, graph, CodeGraphNode.id.in_(batch), limit=len(batch))
        found.update({row["id"]: row for row in rows})
    return [found[key] for key in keys if key in found]


async def _edge_page(db, scope, graph, *conditions, limit: int) -> list[dict]:
    edge = CodeGraphEdge
    columns = (
        edge.id, edge.source_node_id, edge.target_node_id, edge.relation, edge.confidence, edge.edge_metadata
    )
    statement = scoped_rows(select(*columns), edge, scope, [graph]).where(*conditions)
    # Containment says least about dependencies, so it is what a limit cuts first.
    structure_last = case((edge.relation.in_(("defines", "contains")), 1), else_=0)
    rows = await db.execute(statement.order_by(structure_last, edge.id).limit(limit))
    return [_edge_row(row) for row in rows.mappings()]


async def _edges_into(db, scope, graph, nodes: dict[str, dict], *, limit: int) -> list[dict]:
    keys = list(nodes)
    found: list[dict] = []
    for start in range(0, len(keys), _ID_BATCH):
        batch = CodeGraphEdge.target_node_id.in_(keys[start : start + _ID_BATCH])
        page = await _edge_page(db, scope, graph, batch, limit=limit - len(found))
        found += page
        if len(found) >= limit:
            break
    return found


async def _unusable_count(db, scope, graph) -> int:
    node = CodeGraphNode
    statement = scoped_rows(select(func.count(node.id)), node, scope, [graph])
    return int(await db.scalar(statement.where(or_(node.is_stale.is_(True), node.path.is_(None), node.path == ""))) or 0)


def _node_row(row: Any) -> dict:
    start, end = _line(row["line_start"]), _line(row["line_end"])
    fields = {key: value for key, value in row.items() if key != _EVIDENCE or value is not None}
    return {**fields, "line_start": start, "line_end": end if end and end >= (start or 1) else None}


def _edge_row(row: Any) -> dict:
    metadata = row["edge_metadata"] if isinstance(row["edge_metadata"], dict) else {}
    return {
        **{key: value for key, value in row.items() if key != "edge_metadata"},
        "line": _line(metadata.get("line")),
    }


def _line(value: Any) -> int | None:
    return value if type(value) is int and value > 0 else None


def _canonical(path: str) -> bool:
    drive = len(path) > 1 and path[1] == ":" and path[0].isalpha()
    unsafe = "\\" in path or "\x00" in path or not path.strip()
    return not (drive or unsafe or any(part in ("", ".", "..") for part in path.split("/")))


__all__ = ["Focus", "LoadedSnapshot", "SnapshotLimits", "load_snapshot", "nodes_at_paths"]
