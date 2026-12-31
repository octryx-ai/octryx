"""Revision-bound impact of one exactly selected node or file across the authorized repositories of a Workspace."""

from __future__ import annotations

import asyncio
from collections.abc import Iterable, Sequence
from typing import Any

from octryx_code_intelligence import Ref, Workspace
from octryx_code_intelligence.traversal import FILE_IMPACT_DECLARATIONS, file_seed_limit
from sqlalchemy import case, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import CodeGraphNode
from app.services.code_intelligence.graph_walk import linked_to_other_file
from app.services.code_intelligence.workspace_graph import (
    WorkspaceGraph,
    describe_coverage,
    describe_repositories,
    join_workspace,
    scope_warnings,
    workspace_status,
)
from app.services.code_intelligence.workspace_scope import (
    RepositoryGraph,
    WorkspaceScope,
    load_workspace_scope,
    scoped_rows,
)
from app.services.code_intelligence.workspace_snapshots import Focus, SnapshotLimits

MAX_CANDIDATES = 50
MAX_DEPTH = 6
MAX_IMPACT_NODES = 500
MAX_SEEDS = 25


async def get_workspace_impact(
    db: AsyncSession,
    *,
    workspace_id: str,
    repository_ids: Iterable[str],
    repository_id: str,
    node_id: str | None = None,
    query: str | None = None,
    path: str | None = None,
    expected_revision: str | None = None,
    declarations: Iterable[Any] = (),
    declaration_warnings: Iterable[dict[str, Any]] = (),
    depth: int = 3,
    max_nodes: int = 100,
    limits: SnapshotLimits | None = None,
) -> dict[str, Any]:
    if not (node_id or query or path):
        raise ValueError("specify node_id, query or path")
    depth, max_nodes = max(1, min(depth, MAX_DEPTH)), max(1, min(max_nodes, MAX_IMPACT_NODES))
    scope = await load_workspace_scope(db, workspace_id=workspace_id, repository_ids=repository_ids)
    report = _report(scope, repository_id, depth, max_nodes)
    graph = scope.find(repository_id)
    if graph is None:
        return {**report, "status": "repository_unavailable"}
    if not graph.run_id:
        return {**report, "status": "graph_not_indexed"}
    report["revision"] = graph.revision
    if expected_revision and expected_revision != graph.revision:
        return {**report, "status": "revision_mismatch"}
    matches = await _select_nodes(db, scope, graph, node_id=node_id, query=query, path=path)
    if len(matches) != 1:
        return {
            **report,
            "status": "needs_clarification" if matches else "node_not_found",
            "candidates": [_candidate(row, graph) for row in matches[:MAX_CANDIDATES]],
            "truncated": len(matches) > MAX_CANDIDATES,
        }
    seeds, more = [matches[0]["id"]], False
    if path and not (node_id or query):
        # Callers may target a declaration without importing its file, so a file starts at both.
        room = min(MAX_SEEDS, file_seed_limit(max_nodes)) - 1
        declared = await _declarations(db, scope, graph, path, limit=room + 1)
        seeds, more = [*seeds, *declared[:room]], len(declared) > room
    joined = await join_workspace(
        db, scope, declarations=declarations, limits=limits, focus={repository_id: Focus(tuple(seeds), depth)}
    )
    # A selected row is absent when its path is not repository-relative or a new run replaced the graph meanwhile.
    present = joined.loaded[repository_id].node_ids
    if seeds[0] not in present:
        return {**report, "status": "node_not_loaded"}
    refs = [Ref(repository_id, graph.revision, key) for key in seeds if key in present]
    origin = (repository_id, path) if path and not (node_id or query) else None
    merged = await asyncio.to_thread(_analyze, joined.workspace, refs, depth, max_nodes, origin)
    contract_warnings = [*declaration_warnings, *joined.contract_warnings]
    result = _finish(report, joined, merged, contract_warnings, seed_limit=more or len(refs) < len(seeds))
    if origin:
        result["affected_files"] = [
            f for f in result["affected_files"] if (f["repository"], f["path"]) != origin
        ]
    return result


async def _select_nodes(db, scope, graph, *, node_id, query, path) -> Sequence[Any]:
    node = CodeGraphNode
    metadata = node.node_metadata
    base = scoped_rows(
        select(node.id, node.external_id, node.node_type, node.name, node.path, node.line_start, node.line_end),
        node,
        scope,
        [graph],
    ).where(node.is_stale.is_(False), node.path.is_not(None), node.path != "")
    if path:
        base = base.where(node.path == path)
    if node_id:
        attempts = [node.id == node_id]
    elif query:
        fields = (node.id, node.external_id, node.name, metadata["qualified_name"].as_string(),
                  metadata["route_path"].as_string())
        attempts = [column == query for column in fields]
    else:
        attempts = [node.node_type == "file"]
    for condition in attempts:
        ordered = base.where(condition).order_by(node.path, node.line_start, node.id)
        rows = (await db.execute(ordered.limit(MAX_CANDIDATES + 1))).mappings().all()
        if rows:
            return rows
    return []


async def _declarations(db, scope: WorkspaceScope, graph: RepositoryGraph, path: str, *, limit: int) -> list[str]:
    node = CodeGraphNode
    statement = scoped_rows(select(node.id), node, scope, [graph]).where(
        node.path == path, node.is_stale.is_(False), node.node_type.in_(sorted(FILE_IMPACT_DECLARATIONS))
    )
    if not graph.run_id:
        return []
    linked = linked_to_other_file(graph.run_id, "incoming", "")
    ordered = statement.order_by(case((linked, 0), else_=1), node.line_start, node.id)
    return list(await db.scalars(ordered.limit(limit)))


def _analyze(
    workspace: Workspace, refs: list[Ref], depth: int, max_nodes: int, origin: tuple[str, str] | None = None
) -> dict[str, Any]:
    results = [workspace.impact(ref, depth=depth, max_nodes=max_nodes) for ref in refs]
    seeds = [ref.key() for ref in refs]
    reasons = {reason for result in results for reason in result["limits_reached"]}
    best: dict[str, dict] = {}
    for item in (item for result in results for item in result["paths"] if item["node_id"] not in seeds):
        known = best.get(item["node_id"])
        if known is None or _path_rank(item) < _path_rank(known):
            best[item["node_id"]] = item
    # Every node on a shortest path has a shorter path itself, so cutting by distance never breaks a chain.
    def priority(item: dict) -> tuple:
        local = (item["repository"], item["path"]) == origin
        return item["distance"], item["evidence"] == "structure", local, item["path"] or "", item["node_id"]

    paths = sorted(best.values(), key=priority)
    room = max_nodes - len(seeds)
    if len(paths) > room:
        reasons.add("node_limit")
    paths = paths[:room]
    kept = {*seeds, *(item["node_id"] for item in paths)}
    nodes = {node["id"]: node for result in results for node in result["nodes"] if node["id"] in kept}
    edges = {
        edge["id"]: edge
        for result in results
        for edge in result["edges"]
        if edge["source_node_id"] in kept and edge["target_node_id"] in kept
    }
    tests: dict[str, dict] = {}
    for item in (item for result in results for item in result["test_candidates"]):
        if item.get("source_node_id", item["node_id"]) in kept:
            known = tests.get(item["node_id"])
            if known is None or (item["reason"] == "tested_by") > (known["reason"] == "tested_by"):
                tests[item["node_id"]] = item
    if len(tests) > max_nodes:
        reasons.add("test_limit")
    ordered = sorted(tests.values(), key=lambda t: (t["reason"] != "tested_by", t["path"] or "", t["node_id"]))
    return {
        "seed_ids": seeds,
        "nodes": list(nodes.values()),
        "edges": list(edges.values()),
        "paths": paths,
        "test_candidates": ordered[:max_nodes],
        "limits_reached": reasons,
        "warnings": results[0]["warnings"],
        "warning_count": results[0]["warning_count"],
    }


def _path_rank(item: dict) -> tuple:
    return item["distance"], item["evidence"] != "static", item["evidence"] == "structure", item["node_ids"]


def _finish(
    report: dict, joined: WorkspaceGraph, merged: dict, contract_warnings: list[dict], *, seed_limit: bool
) -> dict[str, Any]:
    scope = joined.scope
    reached = merged["limits_reached"].union(joined.limits_reached, {"seed_limit"} if seed_limit else ())
    # Snapshot warnings already repeat the warnings of their own graph; only unloaded repositories are missing.
    missing = [row for row in scope_warnings(scope) if row["repository"] not in joined.loaded]
    files = {
        (item["repository"], item["revision"], item["path"])
        for item in merged["paths"]
        if item["evidence"] != "structure"
    }
    warned = bool(merged["warning_count"] or missing or contract_warnings)
    return {
        **report,
        **merged,
        "status": workspace_status(scope, truncated=bool(reached), warned=warned),
        "truncated": bool(reached),
        "limits_reached": sorted(reached),
        "affected_files": [
            {"repository": repository, "revision": revision, "path": path}
            for repository, revision, path in sorted(files)
        ],
        "repositories": describe_repositories(scope, joined.loaded),
        "contract_link_count": len(joined.links),
        "contract_warnings": contract_warnings,
        "warnings": [*missing, *merged["warnings"]],
        "warning_count": merged["warning_count"] + len(missing),
    }


def _report(scope: WorkspaceScope, repository_id: str, depth: int, max_nodes: int) -> dict[str, Any]:
    warnings = scope_warnings(scope)
    return {
        "workspace_id": scope.workspace_id,
        "repository_id": repository_id,
        "revision": None,
        "status": "ready",
        "truncated": False,
        **{key: [] for key in ("seed_ids", "nodes", "edges", "paths", "test_candidates", "affected_files")},
        "candidates": [],
        "limits": {"depth": depth, "max_nodes": max_nodes},
        "limits_reached": [],
        "repositories": describe_repositories(scope),
        "coverage": describe_coverage(scope),
        "contract_link_count": 0,
        "contract_warnings": [],
        "warnings": warnings,
        "warning_count": len(warnings),
    }


def _candidate(row: Any, graph: RepositoryGraph) -> dict[str, Any]:
    return {**row, "repository": graph.repository_id, "revision": graph.revision}


__all__ = ["get_workspace_impact"]
