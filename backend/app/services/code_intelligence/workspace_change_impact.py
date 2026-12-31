"""Combined impact of the files of one reviewed change across the authorized repositories of a Workspace."""

from __future__ import annotations

import asyncio
import logging
from collections import defaultdict
from collections.abc import Awaitable, Iterable
from typing import Any, cast

from octryx_code_intelligence.change_impact import Location
from octryx_code_intelligence.traversal import FILE_IMPACT_DECLARATIONS
from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import CodeGraphNode
from app.services.code_intelligence.change_insights import change_insights
from app.services.code_intelligence.contract_inputs import load_declared_contracts
from app.services.code_intelligence.graph_walk import linked_to_other_file
from app.services.code_intelligence.snapshot_history import history_cache
from app.services.code_intelligence.workspace_graph import (
    MAX_WORKSPACE_NODES,
    describe_repositories,
    join_workspace,
    workspace_status,
)
from app.services.code_intelligence.workspace_impact import MAX_DEPTH
from app.services.code_intelligence.workspace_scope import (
    RepositoryGraph,
    WorkspaceScope,
    load_workspace_scope,
    scoped_rows,
)
from app.services.code_intelligence.workspace_snapshots import Focus, SnapshotLimits

MAX_CHANGED_FILES = 300
MAX_CHANGE_NODES = 10_000
MAX_RESULT_FILES = 2000
# The insights stop after the first limit, plus at most one statement that is still running then.
INSIGHTS_SECONDS = 8.0
INSIGHTS_STATEMENT_MS = 4000

logger = logging.getLogger(__name__)


async def get_workspace_change_impact(
    db: AsyncSession,
    *,
    workspace_id: str,
    repository_ids: Iterable[str],
    files: Iterable[Location],
    depth: int = MAX_DEPTH,
    max_nodes: int = MAX_CHANGE_NODES,
    max_files: int = MAX_RESULT_FILES,
    limits: SnapshotLimits | None = None,
    include_insights: bool = True,
) -> dict[str, Any]:
    # Analyze ``files``, each a repository, a revision and a path, on one load of the graph.
    # A file that is not indexed at exactly its revision is missing from ``analyzed_files``, and the status says so.
    # The insights are optional: when they fail or take too long, ``insights_unavailable`` is true and the rest stands.
    ids, wanted = list(repository_ids), set(files)
    if not 1 <= len(wanted) <= MAX_CHANGED_FILES:
        raise ValueError(f"expected 1 to {MAX_CHANGED_FILES} files")
    scope = await load_workspace_scope(db, workspace_id=workspace_id, repository_ids=ids)
    current = {(graph.repository_id, graph.revision): graph for graph in scope.published}
    paths: dict[tuple[str, str | None], list[str]] = defaultdict(list)
    for repository, revision, path in sorted(wanted):
        if (repository, revision) in current:
            paths[repository, revision].append(path)
    if not paths:
        insights = await _insights(db, scope, wanted) if include_insights else {}
        return _report(scope, status="partial", repositories=describe_repositories(scope), **insights)

    declared = await load_declared_contracts(db, workspace_id=workspace_id, repository_ids=ids)
    # Half of a repository's share, because the declared contract endpoints can take the other half.
    share = min((limits or SnapshotLimits()).nodes, MAX_WORKSPACE_NODES // len(scope.published))
    focus = {}
    for key, changed in paths.items():
        start = await _start_nodes(db, scope, current[key], changed, limit=max(1, share // 2))
        focus[key[0]] = Focus(tuple(start), depth)
    joined = await join_workspace(db, scope, declarations=declared.rows, limits=limits, focus=focus)
    result = await asyncio.to_thread(
        joined.workspace.change_impact, wanted, depth=depth, max_nodes=max_nodes, max_files=max_files
    )
    reached = sorted({*joined.limits_reached, *result["limits_reached"]})
    warned = bool(
        len(result["analyzed_files"]) < len(wanted)
        or result["warning_count"]
        or declared.warnings
        or joined.contract_warnings
    )
    return _report(
        scope,
        status=workspace_status(scope, truncated=bool(reached), warned=warned),
        repositories=describe_repositories(scope, joined.loaded),
        affected_files=result["affected_files"],
        test_candidates=result["test_candidates"],
        analyzed_files=result["analyzed_files"],
        limits_reached=reached,
        **(await _insights(db, scope, wanted) if include_insights else {}),
    )


async def _insights(db: AsyncSession, scope: WorkspaceScope, wanted: set[Location]) -> dict[str, Any]:
    # The optional leads, kept from delaying or breaking the graph result and the transaction of the caller.
    try:
        savepoint = await db.begin_nested()
        try:
            if db.get_bind().dialect.name == "postgresql":
                await db.execute(select(func.set_config("statement_timeout", str(INSIGHTS_STATEMENT_MS), True)))
            with history_cache():
                async with asyncio.timeout(INSIGHTS_SECONDS):
                    rows = await change_insights(cast(AsyncSession, _SettledReads(db)), scope, wanted)
        finally:
            # These are reads only, and the rollback also restores the statement timeout of the caller.
            await savepoint.rollback()
    except Exception as error:
        # Insights are optional: a failed query or the time limit must not lose the graph result, so it is reported.
        logger.warning("Change insights are unavailable: %s", type(error).__name__)
        return {"insights": [], "insights_unavailable": True}
    return {"insights": rows}


class _SettledReads:
    # The reads of a session, where a cancelled one still finishes before the cancellation goes on.
    # SQLAlchemy drops the connection when a running statement is cancelled, and the caller's transaction with it.

    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    async def execute(self, *args: Any, **kwargs: Any) -> Any:
        return await _settled(self._db.execute(*args, **kwargs))

    async def scalar(self, *args: Any, **kwargs: Any) -> Any:
        return await _settled(self._db.scalar(*args, **kwargs))

    async def scalars(self, *args: Any, **kwargs: Any) -> Any:
        return await _settled(self._db.scalars(*args, **kwargs))


async def _settled(read: Awaitable[Any]) -> Any:
    task = asyncio.ensure_future(read)
    try:
        return await asyncio.shield(task)
    except asyncio.CancelledError:
        await asyncio.gather(task, return_exceptions=True)
        raise


async def _start_nodes(
    db: AsyncSession, scope: WorkspaceScope, graph: RepositoryGraph, paths: list[str], *, limit: int
) -> list[str]:
    # The changed files, then their declarations, so a graph over its limits is read around them first.
    node = CodeGraphNode
    statement = scoped_rows(select(node.id), node, scope, [graph]).where(
        node.path.in_(paths),
        node.is_stale.is_(False),
        node.node_type.in_(sorted(FILE_IMPACT_DECLARATIONS | {"file"})),
    )
    linked = linked_to_other_file(graph.run_id or "", "incoming", "")
    rank = case((node.node_type == "file", 0), (linked, 1), else_=2)
    return list(await db.scalars(statement.order_by(rank, node.path, node.line_start, node.id).limit(limit)))


def _report(scope: WorkspaceScope, *, status: str, repositories: list[dict], **found: Any) -> dict[str, Any]:
    return {
        "workspace_id": scope.workspace_id,
        "status": status,
        "repositories": repositories,
        "affected_files": [],
        "test_candidates": [],
        "analyzed_files": [],
        "limits_reached": [],
        **found,
    }


__all__ = ["MAX_CHANGED_FILES", "get_workspace_change_impact"]
