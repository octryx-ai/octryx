"""``/api/v1/workspaces/{workspace_id}/repositories/code-graph``: the published code graph of several repositories."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_db
from app.models import CodeRepository, User
from app.services.auth import get_current_user
from app.services.code_intelligence.contract_inputs import load_declared_contracts
from app.services.code_intelligence.delivery_trace import get_delivery_trace
from app.services.code_intelligence.repository import can_read_repository
from app.services.code_intelligence.work_evidence import attach_work_evidence
from app.services.code_intelligence.workspace_architecture import get_workspace_architecture
from app.services.code_intelligence.workspace_change_impact import MAX_CHANGED_FILES, get_workspace_change_impact
from app.services.code_intelligence.workspace_graph import get_workspace_summary, load_workspace_graph
from app.services.code_intelligence.workspace_impact import MAX_DEPTH, MAX_IMPACT_NODES, get_workspace_impact
from app.services.code_intelligence.workspace_scope import MAX_REPOSITORIES
from app.services.knowledge.access.authorization import authorize_workspace
from app.services.knowledge.ledger.errors import EvidenceLedgerError
from app.time_utils import ensure_utc

from ..knowledge._knowledge_evidence_http import evidence_http_error

# Mounted inside the Workspace repositories, so an API key needs ``source_control:read`` here as well.
router = APIRouter(prefix="/code-graph")

# PostgreSQL refuses a NUL in a text parameter.
_NO_NUL = r"^[^\x00]+$"
RepositoryId = Annotated[str, StringConstraints(min_length=1, max_length=36, pattern=_NO_NUL)]
RepositoryIds = Annotated[list[RepositoryId], Query(min_length=1, max_length=MAX_REPOSITORIES)]
Selector = Annotated[str | None, Query(min_length=1, max_length=1000, pattern=_NO_NUL)]


class ChangedFile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    repository: RepositoryId
    revision: Annotated[str, StringConstraints(min_length=1, max_length=100, pattern=_NO_NUL)]
    path: Annotated[str, StringConstraints(min_length=1, max_length=1000, pattern=_NO_NUL)]


class ChangeImpactRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    repository_ids: list[RepositoryId] = Field(min_length=1, max_length=MAX_REPOSITORIES)
    files: list[ChangedFile] = Field(min_length=1, max_length=MAX_CHANGED_FILES)


async def _reader(
    workspace_id: str, response: Response, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db),
) -> str:
    response.headers["Cache-Control"] = "private, no-store"
    try:
        return (await authorize_workspace(db, current_user=user, workspace_id=workspace_id)).project_id
    except EvidenceLedgerError as error:
        raise evidence_http_error(error) from None


async def _readable(db: AsyncSession, workspace: str) -> list[CodeRepository]:
    rows = await db.scalars(
        select(CodeRepository)
        .where(CodeRepository.project_id == workspace, CodeRepository.is_active.is_(True))
        .order_by(CodeRepository.name, CodeRepository.id)
    )
    return [row for row in rows if can_read_repository(row)]


async def _selected(db: AsyncSession, workspace: str, repository_ids: list[str]) -> list[str]:
    readable = {row.id for row in await _readable(db, workspace)}
    if not readable.issuperset(repository_ids):
        # One answer for an unknown, foreign, inactive and closed repository, and never a result without it.
        raise HTTPException(404, {"code": "repository_not_found",
                                  "message": "A named repository is not available in this Workspace."})
    return list(dict.fromkeys(repository_ids))


async def _contracts(db: AsyncSession, workspace: str, ids: list[str]) -> dict[str, Any]:
    declared = await load_declared_contracts(db, workspace_id=workspace, repository_ids=ids)
    if not declared.rows:
        return {"status": "partial" if declared.warnings else "not_declared", "link_count": 0,
                "warnings": declared.warnings, "limits_reached": []}
    graph = await load_workspace_graph(db, workspace_id=workspace, repository_ids=ids, declarations=declared.rows)
    warnings, limits = [*declared.warnings, *graph.contract_warnings], graph.limits_reached
    return {"status": "partial" if warnings or limits else "verified", "link_count": len(graph.links),
            "warnings": warnings, "limits_reached": limits}


@router.get("/repositories")
async def list_graph_repositories(
    workspace: str = Depends(_reader), db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    return {"workspace_id": workspace, "max_selection": MAX_REPOSITORIES, "items": [
        {"id": row.id, "name": row.name, "provider": row.provider, "default_branch": row.default_branch,
         "index_status": row.last_index_status,
         "last_indexed_at": ensure_utc(row.last_indexed_at).isoformat() if row.last_indexed_at else None}
        for row in await _readable(db, workspace)]}


@router.get("/summary")
async def get_graph_summary(
    repository_ids: RepositoryIds, workspace: str = Depends(_reader), db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    ids = await _selected(db, workspace, repository_ids)
    summary = await get_workspace_summary(db, workspace_id=workspace, repository_ids=ids)
    return {**summary, "contracts": await _contracts(db, workspace, ids)}


@router.get("/architecture")
async def get_graph_architecture(
    repository_ids: RepositoryIds, workspace: str = Depends(_reader), db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    ids = await _selected(db, workspace, repository_ids)
    return await get_workspace_architecture(db, workspace_id=workspace, repository_ids=ids)


@router.get("/impact")
async def get_graph_impact(
    repository_ids: RepositoryIds,
    repository_id: Annotated[str, Query(min_length=1, max_length=36)],
    node_id: Selector = None,
    query: Selector = None,
    path: Selector = None,
    expected_revision: Annotated[str | None, Query(min_length=1, max_length=100)] = None,
    depth: Annotated[int, Query(ge=1, le=MAX_DEPTH)] = 3,
    max_nodes: Annotated[int, Query(ge=1, le=MAX_IMPACT_NODES)] = 100,
    workspace: str = Depends(_reader),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    ids = await _selected(db, workspace, repository_ids)
    if repository_id not in ids:
        raise HTTPException(422, {"code": "repository_not_selected",
                                  "message": "repository_id must be one of repository_ids."})
    if not (node_id or query or path):
        raise HTTPException(422, {"code": "selector_required", "message": "Name a node_id, a query or a path."})
    declared = await load_declared_contracts(db, workspace_id=workspace, repository_ids=ids)
    return await get_workspace_impact(
        db, workspace_id=workspace, repository_ids=ids, repository_id=repository_id, node_id=node_id, query=query,
        path=path, expected_revision=expected_revision, depth=depth, max_nodes=max_nodes,
        declarations=declared.rows, declaration_warnings=declared.warnings,
    )


@router.get("/work-item-changes")
async def get_graph_work_item_changes(
    repository_ids: RepositoryIds,
    work_item_key: Annotated[str, Query(min_length=1, max_length=220, pattern=_NO_NUL)],
    request: Request,
    user: User = Depends(get_current_user),
    workspace: str = Depends(_reader),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    # The source scope of a key does not cover Work, and the answer says whether a work item exists.
    if getattr(request.state, "api_key_id", None) is not None:
        raise HTTPException(403, {"state": "denied", "code": "interactive_login_required",
                                  "message": "An API key cannot read work items here."})
    ids = await _selected(db, workspace, repository_ids)
    return await get_delivery_trace(
        db, user, workspace_id=workspace, repository_ids=ids, work_item_key=work_item_key)


# A read. It is a POST only because the files of a change do not fit into a URL.
@router.post("/change-impact")
async def get_graph_change_impact(
    body: ChangeImpactRequest, request: Request, user: User = Depends(get_current_user),
    workspace: str = Depends(_reader), db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    ids = await _selected(db, workspace, body.repository_ids)
    if not {file.repository for file in body.files}.issubset(ids):
        raise HTTPException(422, {"code": "repository_not_selected",
                                  "message": "The repository of each file must be one of repository_ids."})
    result = await get_workspace_change_impact(
        db, workspace_id=workspace, repository_ids=ids,
        files=[(file.repository, file.revision, file.path) for file in body.files],
    )
    if getattr(request.state, "api_key_id", None) is None:
        if await attach_work_evidence(db, user, workspace, result.get("insights", []), repository_ids=ids):
            result["insights_unavailable"] = True
    return result
