"""Which repositories of one Workspace a graph read may touch, and the published graph run of each of them.
Callers authorize the repository ids. A repository outside the Workspace reads exactly like one that does not exist."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import CodeGraphRepository, CodeGraphRun, CodeRepository
from app.services.code_intelligence.repository import can_read_repository
from app.services.code_intelligence.resource_diagnostics import (
    has_valid_resource_diagnostics,
    run_resource_diagnostics,
)

MAX_REPOSITORIES = 25
_PUBLISHED = ("completed", "ready")


@dataclass(frozen=True)
class RepositoryGraph:
    repository_id: str
    name: str
    state: str
    run_id: str | None = None
    graph_repository_id: str | None = None
    revision: str | None = None
    revision_kind: str | None = None
    recorded: dict[str, int] = field(default_factory=dict)
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True)
class WorkspaceScope:
    workspace_id: str
    graphs: tuple[RepositoryGraph, ...]
    unavailable_ids: tuple[str, ...] = ()
    skipped_ids: tuple[str, ...] = ()

    @property
    def requested(self) -> int:
        return len(self.graphs) + len(self.unavailable_ids) + len(self.skipped_ids)

    @property
    def published(self) -> tuple[RepositoryGraph, ...]:
        return tuple(graph for graph in self.graphs if graph.run_id)

    def find(self, repository_id: str) -> RepositoryGraph | None:
        return next((graph for graph in self.graphs if graph.repository_id == repository_id), None)


async def load_workspace_scope(
    db: AsyncSession, *, workspace_id: str, repository_ids: Iterable[str]
) -> WorkspaceScope:
    workspace = str(workspace_id or "").strip()
    if not workspace:
        raise ValueError("workspace_id is required")
    if isinstance(repository_ids, str):
        raise ValueError("repository_ids must be a collection of ids")
    requested = list(dict.fromkeys(key for item in repository_ids if (key := str(item or "").strip())))
    ids, skipped = requested[:MAX_REPOSITORIES], requested[MAX_REPOSITORIES:]
    if not ids:
        return WorkspaceScope(workspace, ())
    rows = await db.execute(
        select(CodeRepository, CodeGraphRepository)
        .outerjoin(CodeGraphRepository, CodeGraphRepository.code_repository_id == CodeRepository.id)
        .where(
            CodeRepository.project_id == workspace,
            CodeRepository.id.in_(ids),
            CodeRepository.is_active.is_(True),
        )
        .order_by(CodeRepository.name, CodeRepository.id)
    )
    graphs = []
    for repo, graph_repo in rows.all():
        if can_read_repository(repo):
            run = await _published_run(db, workspace, repo, graph_repo) if graph_repo else None
            graphs.append(_describe(repo, graph_repo, run))
    found = {graph.repository_id for graph in graphs}
    return WorkspaceScope(workspace, tuple(graphs), tuple(key for key in ids if key not in found), tuple(skipped))


def scoped_rows(
    statement: Select[Any], entity: Any, scope: WorkspaceScope, graphs: Sequence[RepositoryGraph]
) -> Select[Any]:
    # Nodes and edges carry no Workspace of their own, so each read reaches it through the run and the repository.
    return (
        statement.select_from(entity)
        .join(CodeGraphRun, CodeGraphRun.id == entity.run_id)
        .join(CodeRepository, CodeRepository.id == CodeGraphRun.code_repository_id)
        .where(
            CodeRepository.project_id == scope.workspace_id,
            CodeRepository.id.in_([graph.repository_id for graph in graphs]),
            CodeRepository.is_active.is_(True),
            entity.run_id.in_([graph.run_id for graph in graphs]),
            entity.graph_repository_id == CodeGraphRun.graph_repository_id,
            entity.is_current.is_(True),
        )
    )


async def _published_run(db, workspace, repo, graph_repo) -> CodeGraphRun | None:
    run = CodeGraphRun
    statement = (
        select(run)
        .join(CodeRepository, CodeRepository.id == run.code_repository_id)
        .where(
            CodeRepository.project_id == workspace,
            CodeRepository.id == repo.id,
            run.graph_repository_id == graph_repo.id,
            run.status.in_(_PUBLISHED),
        )
    )
    # A named latest run that is not published means a build is open or failed: older rows are no longer current.
    if graph_repo.latest_run_id:
        statement = statement.where(run.id == graph_repo.latest_run_id)
    return await db.scalar(statement.order_by(run.started_at.desc(), run.id).limit(1))


def _describe(repo, graph_repo, run) -> RepositoryGraph:
    indexing, failed = repo.last_index_status == "running", repo.last_index_status == "error"
    if run is None:
        state = "indexing" if indexing else "failed" if failed else "not_indexed"
        return RepositoryGraph(repo.id, repo.name, state, warnings=(f"graph_{state}",))
    stale = bool(run.is_stale or graph_repo.staleness_state == "stale")
    checks = {
        "stale_graph": stale,
        "freshness_unknown": not stale and graph_repo.staleness_state not in ("fresh", "degraded"),
        "parse_errors": graph_repo.staleness_state == "degraded",
        "indexing_in_progress": indexing,
        "latest_index_failed": failed,
        "unresolved_references": bool(run.unresolved_reference_count),
        "incomplete_resource_resolution": _resources_incomplete(run),
        "unknown_revision": not run.commit_hash,
    }
    return RepositoryGraph(
        repository_id=repo.id,
        name=repo.name,
        state="stale" if stale else "ready",
        run_id=run.id,
        graph_repository_id=graph_repo.id,
        # Without a commit the immutable index run still names exactly one state of the graph.
        revision=run.commit_hash or f"run:{run.id}",
        revision_kind="commit" if run.commit_hash else "index_run",
        recorded={
            "files": int(run.file_count or 0),
            "nodes": int(run.node_count or 0),
            "edges": int(run.edge_count or 0),
            "unresolved_references": int(run.unresolved_reference_count or 0),
        },
        warnings=tuple(code for code, applies in checks.items() if applies),
    )


def _resources_incomplete(run: CodeGraphRun) -> bool:
    if not has_valid_resource_diagnostics(run.run_metadata or {}):
        return True
    return any(run_resource_diagnostics(run).values())


__all__ = ["MAX_REPOSITORIES", "RepositoryGraph", "WorkspaceScope", "load_workspace_scope", "scoped_rows"]
