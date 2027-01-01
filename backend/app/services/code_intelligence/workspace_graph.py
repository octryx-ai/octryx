"""Join the authorized repository snapshots of one Workspace, and count what their published runs hold."""

from __future__ import annotations

import asyncio
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from typing import Any

from octryx_code_intelligence import Link, Snapshot, Workspace
from octryx_code_intelligence.contracts import resolve_contracts
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import CodeGraphEdge, CodeGraphNode
from app.services.code_intelligence.contract_inputs import enrich_snapshot
from app.services.code_intelligence.manifest_links import manifest_links
from app.services.code_intelligence.workspace_scope import WorkspaceScope, load_workspace_scope, scoped_rows
from app.services.code_intelligence.workspace_snapshots import (
    Focus,
    LoadedSnapshot,
    SnapshotLimits,
    load_snapshot,
    nodes_at_paths,
)

MAX_WORKSPACE_NODES = 20_000
MAX_WORKSPACE_EDGES = 60_000


@dataclass(frozen=True)
class WorkspaceGraph:
    scope: WorkspaceScope
    workspace: Workspace
    loaded: Mapping[str, LoadedSnapshot]
    links: tuple[Link, ...]
    contract_warnings: tuple[Any, ...]

    @property
    def limits_reached(self) -> list[str]:
        reasons = {reason for item in self.loaded.values() for reason in item.limits_reached}
        return sorted(reasons | ({"repository_limit"} if self.scope.skipped_ids else set()))


async def load_workspace_graph(
    db: AsyncSession,
    *,
    workspace_id: str,
    repository_ids: Iterable[str],
    declarations: Iterable[Any] = (),
    limits: SnapshotLimits | None = None,
) -> WorkspaceGraph:
    scope = await load_workspace_scope(db, workspace_id=workspace_id, repository_ids=repository_ids)
    return await join_workspace(db, scope, declarations=declarations, limits=limits)


async def join_workspace(
    db: AsyncSession,
    scope: WorkspaceScope,
    *,
    declarations: Iterable[Any] = (),
    limits: SnapshotLimits | None = None,
    focus: Mapping[str, Focus] | None = None,
) -> WorkspaceGraph:
    count = max(1, len(scope.published))
    wanted = limits or SnapshotLimits()
    share = SnapshotLimits(
        nodes=min(wanted.nodes, MAX_WORKSPACE_NODES // count), edges=min(wanted.edges, MAX_WORKSPACE_EDGES // count)
    )
    declared = tuple(declarations)
    loaded = {}
    for graph in scope.published:
        start = (focus or {}).get(graph.repository_id) or Focus(())
        # A contract endpoint must be in the snapshot, or a large repository could never verify its declaration.
        paths = _declared_paths(declared, graph.repository_id)
        endpoints = await nodes_at_paths(db, scope, graph, paths, limit=max(1, share.nodes // 2))
        start = Focus(tuple(dict.fromkeys([*start.node_ids, *endpoints])), start.depth)
        loaded[graph.repository_id] = await load_snapshot(db, scope, graph, limits=share, focus=start)
        if paths:
            item = loaded[graph.repository_id]
            snapshot = await enrich_snapshot(
                db, workspace_id=scope.workspace_id, repository_id=graph.repository_id,
                snapshot=item.snapshot, declarations=declared,
            )
            loaded[graph.repository_id] = replace(item, snapshot=snapshot)
    snapshots = [item.snapshot for item in loaded.values()]
    updates = await manifest_links(db, scope, snapshots)
    workspace, links, warnings = await asyncio.to_thread(_join, snapshots, declared, updates)
    return WorkspaceGraph(scope, workspace, loaded, links, warnings)


async def get_workspace_summary(
    db: AsyncSession, *, workspace_id: str, repository_ids: Iterable[str]
) -> dict[str, Any]:
    scope = await load_workspace_scope(db, workspace_id=workspace_id, repository_ids=repository_ids)
    node_types = await _counts(db, scope, CodeGraphNode, CodeGraphNode.node_type)
    relations = await _counts(db, scope, CodeGraphEdge, CodeGraphEdge.relation)
    limits = ["repository_limit"] if scope.skipped_ids else []
    repositories = describe_repositories(scope)
    for row in repositories:
        run_id = row["run_id"]
        row["counts"] = (
            {"nodes": sum(node_types[run_id].values()), "edges": sum(relations[run_id].values())} if run_id else None
        )
    return {
        "workspace_id": scope.workspace_id,
        "status": workspace_status(scope, truncated=bool(limits)),
        "repositories": repositories,
        "totals": {
            "repositories_counted": len(scope.published),
            "nodes": sum(sum(counts.values()) for counts in node_types.values()),
            "edges": sum(sum(counts.values()) for counts in relations.values()),
        },
        "node_types": _merged(node_types),
        "relations": _merged(relations),
        "coverage": describe_coverage(scope),
        "limits_reached": limits,
        "warnings": scope_warnings(scope),
    }


def describe_repositories(
    scope: WorkspaceScope, loaded: Mapping[str, LoadedSnapshot] | None = None
) -> list[dict[str, Any]]:
    rows = []
    for graph in scope.graphs:
        item = (loaded or {}).get(graph.repository_id)
        rows.append(
            {
                "id": graph.repository_id,
                "name": graph.name,
                "state": graph.state,
                "run_id": graph.run_id,
                "revision": graph.revision,
                "revision_kind": graph.revision_kind,
                "recorded": graph.recorded or None,
                "warnings": list(graph.warnings),
                "loaded": {
                    "nodes": len(item.node_ids),
                    "edges": item.edge_count,
                    "omitted_nodes": item.omitted_nodes,
                    "omitted_edges": item.omitted_edges,
                    "limits_reached": list(item.limits_reached),
                }
                if item
                else None,
            }
        )
    return rows


def describe_coverage(scope: WorkspaceScope) -> dict[str, Any]:
    return {
        "scope": "indexed_static_dependencies",
        "repositories_requested": scope.requested,
        "repositories_available": len(scope.graphs),
        "repositories_indexed": len(scope.published),
        "unavailable_repository_ids": list(scope.unavailable_ids),
        "skipped_repository_ids": list(scope.skipped_ids),
        "unresolved_references": sum(graph.recorded["unresolved_references"] for graph in scope.published),
    }


def scope_warnings(scope: WorkspaceScope) -> list[dict[str, Any]]:
    rows = [{"repository": graph.repository_id, "warning": code} for graph in scope.graphs for code in graph.warnings]
    return rows + [{"repository": key, "warning": "repository_unavailable"} for key in scope.unavailable_ids]


def workspace_status(scope: WorkspaceScope, *, truncated: bool = False, warned: bool = False) -> str:
    if not scope.graphs:
        return "no_repositories"
    if not scope.published:
        return "graph_not_indexed"
    if truncated:
        return "truncated"
    return "partial" if warned or scope_warnings(scope) else "ready"


def _join(snapshots: list[Snapshot], declarations: tuple[Any, ...], updates: tuple[Link, ...] = ()) -> tuple[Workspace, tuple, tuple]:
    links, warnings = resolve_contracts(snapshots, declarations) if declarations else ([], [])
    connected = (*links, *updates)
    return Workspace(snapshots, connected), connected, tuple(warnings)


def _declared_paths(declarations: tuple[Any, ...], repository_id: str) -> set[str]:
    rows = [row for row in declarations if isinstance(row, Mapping)]
    paths = [row.get(f"{side}_path") for row in rows for side in ("consumer", "provider")
             if row.get(side) == repository_id]
    return {path for path in paths if isinstance(path, str) and path and "\x00" not in path}


async def _counts(db, scope, entity, column) -> dict[str, Counter]:
    counts: dict[str, Counter] = defaultdict(Counter)
    if scope.published:
        statement = scoped_rows(select(entity.run_id, column, func.count(entity.id)), entity, scope, scope.published)
        for run_id, value, count in (await db.execute(statement.group_by(entity.run_id, column))).all():
            counts[run_id][value] = int(count)
    return counts


def _merged(counts: Mapping[str, Counter]) -> dict[str, int]:
    total: Counter = Counter()
    for item in counts.values():
        total.update(item)
    return dict(sorted(total.items(), key=lambda pair: (-pair[1], pair[0])))


__all__ = [
    "WorkspaceGraph",
    "describe_coverage",
    "describe_repositories",
    "get_workspace_summary",
    "join_workspace",
    "load_workspace_graph",
    "scope_warnings",
    "workspace_status",
]
