"""File-level reads for repositories whose symbol snapshot was cut, so early symbols cannot hide later files."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping
from typing import Any

from octryx_code_intelligence.architecture import NOT_DEPENDENCIES, VERIFIED_CONFIDENCE, file_id
from sqlalchemy import and_, case, func, literal, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.models import CodeGraphEdge, CodeGraphNode
from app.services.code_intelligence.workspace_graph import WorkspaceGraph
from app.services.code_intelligence.workspace_scope import RepositoryGraph, WorkspaceScope, scoped_rows
from app.services.code_intelligence.workspace_snapshots import SnapshotLimits
from app.services.code_intelligence.workspace_snapshots import _canonical as valid_path

MAX_WORKSPACE_FILES = 20_000
MAX_WORKSPACE_LINKS = 60_000
_CUT = {"node_limit", "edge_limit"}


async def replace_cut_repositories(
    db: AsyncSession, graph: WorkspaceGraph, projected: Mapping[str, Any], limits: SnapshotLimits | None
) -> tuple[list[dict], list[dict], bool]:
    # Return files, links and whether links were cut. Links between repositories are kept as projected.
    published = graph.scope.published
    cut = [item for item in published if _CUT & set(graph.loaded[item.repository_id].limits_reached)]
    if not cut:
        return projected["files"], projected["links"], False
    max_files, max_links = MAX_WORKSPACE_FILES // len(published), MAX_WORKSPACE_LINKS // len(published)
    if limits:
        max_files, max_links = min(max_files, limits.nodes), min(max_links, limits.edges)

    replaced = {item.repository_id for item in cut}
    known = {row["id"]: row for row in projected["files"]}
    files = {key: row for key, row in known.items() if row["repository"] not in replaced}
    links = []
    endpoints: dict[str, set[str]] = defaultdict(set)
    for link in projected["links"]:
        source, target = known[link["source"]], known[link["target"]]
        if source["repository"] != target["repository"]:
            for row in (source, target):
                endpoints[row["repository"]].add(row["path"])
        elif source["repository"] in replaced:
            continue
        links.append(link)

    links_cut = False
    for item in cut:
        key = (item.repository_id, item.revision)
        required = endpoints[item.repository_id]
        paths, last = await _paths(db, graph.scope, item, required, max_files)
        for path in paths:
            row_id = file_id((*key, path))
            files[row_id] = {"id": row_id, "repository": key[0], "revision": key[1], "path": path}
        found, more = await _links(db, graph.scope, item, required, last, max_links)
        links_cut |= more
        links += [
            {"source": file_id((*key, source)), "target": file_id((*key, target)), **values}
            for (source, target), values in found.items()
        ]

    ordered = sorted(
        (row for row in files.values() if valid_path(row["path"])),
        key=lambda row: (row["repository"], row["revision"], row["path"]),
    )
    position = {row["id"]: index for index, row in enumerate(ordered)}
    # A run can change between the path and edge reads. Never return links to absent files.
    links = [row for row in links if row["source"] in position and row["target"] in position]
    links.sort(key=lambda row: (position[row["source"]], position[row["target"]]))
    return ordered, links, links_cut


async def _paths(
    db: AsyncSession, scope: WorkspaceScope, graph: RepositoryGraph, required: set[str], limit: int
) -> tuple[list[str], str | None]:
    # Return the required paths and the first others, plus the last of those when the limit cut the rest.
    node = CodeGraphNode
    statement = scoped_rows(select(node.path).distinct(), node, scope, [graph]).where(
        node.is_stale.is_(False), _canonical(node.path)
    )
    paths = await db.scalars(statement.order_by(node.path).limit(limit + 1))
    others = [path for path in paths if path not in required]
    kept = others[: max(0, limit - len(required))]
    last = None if len(kept) == len(others) else kept[-1] if kept else ""
    return [*required, *kept], last


async def _links(
    db: AsyncSession, scope: WorkspaceScope, graph: RepositoryGraph, required: set[str], last: str | None, limit: int
) -> tuple[dict[tuple[str, str], dict[str, Any]], bool]:
    # Group the dependencies between the files that ``_paths`` returned, at most ``limit`` pairs of files.
    edge, source, target = CodeGraphEdge, aliased(CodeGraphNode), aliased(CodeGraphNode)
    columns = (
        source.path.label("source"),
        target.path.label("target"),
        edge.relation.label("relation"),
        func.count(edge.id).label("edges"),
        func.min(case((edge.confidence == VERIFIED_CONFIDENCE, 1), else_=0)).label("verified"),
        # Ranks file pairs, not rows, so the limit never cuts a pair between two of its relations.
        func.dense_rank().over(order_by=[source.path, target.path]).label("pair"),
    )
    statement = scoped_rows(select(*columns), edge, scope, [graph])
    for node, node_id in ((source, edge.source_node_id), (target, edge.target_node_id)):
        statement = statement.join(node, node.id == node_id).where(
            node.run_id == edge.run_id,
            node.graph_repository_id == edge.graph_repository_id,
            node.is_current.is_(True),
            node.is_stale.is_(False),
            _canonical(node.path),
        )
        if last is not None:
            statement = statement.where(or_(node.path <= last, node.path.in_(sorted(required))))
    ranked = (
        statement.where(source.path != target.path, edge.relation.not_in(sorted(NOT_DEPENDENCIES)))
        .group_by(source.path, target.path, edge.relation)
        .subquery()
    )
    rows = await db.execute(select(ranked).where(ranked.c.pair <= limit + 1).order_by(ranked.c.pair))
    found: dict[tuple[str, str], dict[str, Any]] = {}
    more = False
    for row in rows:
        if row.pair > limit:
            more = True
            break
        link = found.setdefault((row.source, row.target), {"count": 0, "verified": True, "relations": []})
        link["count"] += row.edges
        link["verified"] = link["verified"] and bool(row.verified)
        link["relations"] = sorted([*link["relations"], row.relation])
    return found, more


def _canonical(path: Any) -> Any:
    # The path rule of the snapshot reader in SQL, so that unusable paths do not take the place of real files.
    wrapped = literal("/").concat(path).concat("/")
    drive = and_(func.substr(path, 2, 1) == ":", func.lower(func.substr(path, 1, 1)).between("a", "z"))
    unsafe = [wrapped.contains(part, autoescape=True) for part in ("//", "/./", "/../", "\\")]
    return and_(path.is_not(None), func.trim(path) != "", ~or_(drive, *unsafe))


__all__ = ["replace_cut_repositories"]
