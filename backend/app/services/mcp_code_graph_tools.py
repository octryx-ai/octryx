"""The code graph for agents over MCP: ``code_graph_search`` and ``code_graph_summary``. Only repositories of the
caller's own Workspaces; results are fenced as data."""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException
from mcp.server.fastmcp import Context
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.graph_ports import graph_ports

from ..models import User
from ..models.runtime.code_intelligence import CodeRepository
from .code_intelligence.repository import can_read_repository, require_read_repository
from .mcp_code_graph_delivery import TraceRepositoryIds, is_delivery_trace, mcp_delivery_trace
from .mcp_knowledge_descriptions import MCP_DESCRIPTIONS

MAX_RESULTS = 50


async def _readable(db: AsyncSession, user: User) -> set[str]:
    from .workspace_access.memberships import get_user_project_ids  # noqa: PLC0415

    return set(await get_user_project_ids(str(user.id), db))


async def _grant_scope(db, user, arguments):
    readable = await _readable(db, user)
    allowed = arguments.get("_grant_projects")
    return readable if allowed is None else readable.intersection(allowed)


async def _repository(db: AsyncSession, user: User, arguments: dict[str, Any]) -> CodeRepository:
    readable = await _grant_scope(db, user, arguments)
    ident = str(arguments.get("repository") or "").strip()
    project_id = str(arguments.get("project_id") or "").strip()
    if not ident:
        raise HTTPException(status_code=400, detail="repository (id or name) is required")
    query = select(CodeRepository).where(CodeRepository.is_active.is_(True), CodeRepository.project_id.in_(readable))
    rows = (await db.execute(query)).scalars().all()
    rows = [r for r in rows if not project_id or r.project_id == project_id]
    found = [r for r in rows if r.id == ident] or [r for r in rows if r.name == ident]
    if len(found) != 1:
        raise HTTPException(
            status_code=404 if not found else 409,
            detail="no repository of your Workspaces has this id or name"
            if not found
            else "several repositories have this name: pass project_id or the repository id",
        )
    require_read_repository(found[0])
    return found[0]


def _pick(row: dict | None, keys: str) -> dict:
    return {key: row[key] for key in keys.split() if row and key in row}


def _node(row: dict | None) -> dict:
    return _pick(row, "id external_id node_type name language path line_start line_end confidence is_stale")


def _base(repo: CodeRepository, result: dict) -> dict:
    return {
        "repository": {"id": repo.id, "name": repo.name, "project_id": repo.project_id},
        "graph": _pick(
            result.get("graph"), "run_id commit_hash status backend staleness_state is_stale node_count edge_count"
        ),
        **_pick(result, "status graph_backend truncated limits"),
    }


async def mcp_code_graph_impact(db: AsyncSession, *, user: User, arguments: dict[str, Any]) -> dict[str, Any]:
    from .code_intelligence.graph_analytics import get_code_graph_affected  # noqa: PLC0415

    repo = await _repository(db, user, arguments)
    selector = {k: str(arguments.get(k) or "").strip() or None for k in ("query", "path", "node_id")}
    if not any(selector.values()):
        raise HTTPException(status_code=400, detail="query, node_id or path is required")
    result = await get_code_graph_affected(
        db=db,
        repository_id=repo.id,
        project_id=repo.project_id,
        **selector,
        depth=int(arguments.get("depth") or 3),
        max_nodes=int(arguments.get("max_nodes") or MAX_RESULTS),
    )
    result = await graph_ports().enrich_impact(
        db,
        result,
        arguments,
        user_id=getattr(user, "id", None),
        project_id=repo.project_id,
        allowed_project_ids=[repo.project_id],
    )
    return {
        **_base(repo, result),
        **_pick(result, "decision_context seed_ids paths test_candidates limits_reached warnings coverage semantics"),
        "start_node": _node(result.get("start_node")) or None,
        "seed_nodes": [_node(n) for n in result.get("seed_nodes", [])],
        "affected_nodes": [_node(n) for n in result.get("affected_nodes", [])],
        "candidates": [_node(n) for n in result.get("candidates", [])],
        "edges": [
            _pick(e, "id source_node_id target_node_id relation confidence line") for e in result.get("edges", [])
        ],
    }


async def mcp_code_graph_search(db: AsyncSession, *, user: User, arguments: dict[str, Any]) -> dict[str, Any]:
    from .code_intelligence.graph_queries import get_code_graph_search  # noqa: PLC0415

    repo = await _repository(db, user, arguments)
    result = await get_code_graph_search(
        db=db,
        repository_id=repo.id,
        project_id=repo.project_id,
        query=str(arguments.get("query") or ""),
        language=str(arguments.get("language") or "") or None,
        path=str(arguments.get("path") or "") or None,
        limit=max(1, min(int(arguments.get("limit") or 20), MAX_RESULTS)),
    )
    return {
        **_base(repo, result),
        **_pick(result, "count query"),
        "matches": [{"node": _node(item["node"]), **_pick(item, "match score")} for item in result.get("matches", [])],
    }


async def mcp_code_graph_summary(db: AsyncSession, *, user: User, arguments: dict[str, Any]) -> dict[str, Any]:
    from .code_intelligence.graph_admin import get_code_graph_admin_status_for_repository  # noqa: PLC0415

    if is_delivery_trace(arguments):
        projects = await _grant_scope(db, user, arguments)
        return await mcp_delivery_trace(db, user=user, arguments=arguments, projects=projects)
    if not str(arguments.get("repository") or "").strip():
        readable = await _grant_scope(db, user, arguments)
        rows = (
            (
                await db.execute(
                    select(CodeRepository).where(
                        CodeRepository.is_active.is_(True), CodeRepository.project_id.in_(readable)
                    )
                )
            )
            .scalars()
            .all()
        )
        project = str(arguments.get("project_id") or "").strip()
        rows = sorted(
            (r for r in rows if (not project or project == r.project_id) and can_read_repository(r)),
            key=lambda r: (r.name, r.id),
        )
        return {
            "truncated": len(rows) > MAX_RESULTS,
            "repositories": [
                {
                    "id": repo.id,
                    "name": repo.name,
                    "project_id": repo.project_id,
                    "graph_backend": repo.graph_backend,
                    "last_indexed_at": str(repo.last_indexed_at or "") or None,
                }
                for repo in rows
            ][:MAX_RESULTS],
        }
    repo = await _repository(db, user, arguments)
    status = await get_code_graph_admin_status_for_repository(db, repo=repo, run_limit=1, stale_limit=10, error_limit=5)
    keep = (
        "status",
        "repository_id",
        "backend",
        "staleness_state",
        "summary",
        "metrics",
        "stale_files",
        "parse_errors",
    )
    return {
        "repository": {"id": repo.id, "name": repo.name, "default_branch": repo.default_branch},
        **{key: status.get(key) for key in keep if key in status},
        "mirror": {key: value for key, value in dict(status.get("mirror") or {}).items() if key != "path"} or None,
    }


MCP_CODE_GRAPH_TOOL_HANDLERS = {
    "code_graph_impact": mcp_code_graph_impact,
    "code_graph_search": mcp_code_graph_search,
    "code_graph_summary": mcp_code_graph_summary,
}


def register_code_graph_tools(server: Any, call: Any) -> None:
    _register_impact(server, call)

    @server.tool(description=MCP_DESCRIPTIONS["code_graph_search"])
    async def code_graph_search(
        query: str,
        repository: str,
        project_id: str = "",
        language: str = "",
        path: str = "",
        limit: int = 20,
        ctx: Context | None = None,
    ) -> dict[str, Any]:
        return await call(
            ctx,
            "code_graph_search",
            {
                "query": query,
                "repository": repository,
                "project_id": project_id,
                "language": language,
                "path": path,
                "limit": limit,
            },
        )

    @server.tool(description=MCP_DESCRIPTIONS["code_graph_summary"])
    async def code_graph_summary(
        repository: str = "",
        project_id: str = "",
        work_item_key: str = "",
        repository_ids: TraceRepositoryIds | None = None,
        ctx: Context | None = None,
    ) -> dict[str, Any]:
        arguments: dict[str, Any] = {"repository": repository, "project_id": project_id}
        if work_item_key or repository_ids is not None:
            arguments.update(work_item_key=work_item_key, repository_ids=repository_ids)
        return await call(ctx, "code_graph_summary", arguments)


__all__ = ["MCP_CODE_GRAPH_TOOL_HANDLERS", "register_code_graph_tools"]


def _register_impact(server, call):
    @server.tool(description=MCP_DESCRIPTIONS["code_graph_impact"])
    async def code_graph_impact(
        repository: str,
        query: str = "",
        node_id: str = "",
        path: str = "",
        project_id: str = "",
        depth: int = 3,
        max_nodes: int = 50,
        include_decisions: bool = True,
        as_of: str | None = None,
        observed_on: str | None = None,
        ctx: Context | None = None,
    ) -> dict[str, Any]:
        return await call(
            ctx,
            "code_graph_impact",
            {
                "repository": repository,
                "query": query,
                "node_id": node_id,
                "path": path,
                "project_id": project_id,
                "depth": depth,
                "max_nodes": max_nodes,
                "include_decisions": include_decisions,
                "as_of": as_of,
                "observed_on": observed_on,
            },
        )
