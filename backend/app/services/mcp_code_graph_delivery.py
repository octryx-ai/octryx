"""The Work Item mode of ``code_graph_summary``: one item traced across named repositories of one Workspace."""

from __future__ import annotations

from contextvars import ContextVar
from typing import Annotated, Any

from fastapi import HTTPException
from pydantic import Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import User
from ..models.runtime.code_intelligence import CodeRepository
from .code_intelligence.repository import can_read_repository
from .mcp_work_access import WORK_MCP_SCOPE

# Set only by the authenticated pool turn binder, never from tool arguments.
verified_trace_turn: ContextVar[tuple[str, str] | None] = ContextVar("verified_trace_turn", default=None)

MAX_TRACE_REPOSITORIES = 10
MAX_WORK_ITEM_KEY = 220

TraceRepositoryIds = Annotated[
    list[str], Field(min_length=1, max_length=MAX_TRACE_REPOSITORIES, json_schema_extra={"uniqueItems": True})
]


def is_delivery_trace(arguments: dict[str, Any]) -> bool:
    # Either argument selects the mode, so an incomplete request is refused and never answered as a plain summary.
    return bool(arguments.get("work_item_key")) or arguments.get("repository_ids") is not None


def _invalid(detail: str) -> HTTPException:
    return HTTPException(status_code=400, detail=detail)


def _selection(arguments: dict[str, Any]) -> tuple[str, str, list[str]]:
    key = str(arguments.get("work_item_key") or "").strip()
    if not key or len(key) > MAX_WORK_ITEM_KEY or "\x00" in key:
        raise _invalid(f"work_item_key is required with repository_ids (1 to {MAX_WORK_ITEM_KEY} characters)")
    if str(arguments.get("repository") or "").strip():
        raise _invalid("repository cannot be combined with work_item_key: name the repositories in repository_ids")
    project_id = str(arguments.get("project_id") or "").strip()
    if not project_id:
        raise _invalid("project_id is required with work_item_key")
    ids = arguments.get("repository_ids")
    if (
        not isinstance(ids, list)
        or not 1 <= len(ids) <= MAX_TRACE_REPOSITORIES
        or not all(isinstance(item, str) and item.strip() for item in ids)
        or len(set(ids)) != len(ids)
    ):
        raise _invalid(f"repository_ids must name 1 to {MAX_TRACE_REPOSITORIES} distinct repository ids")
    return key, project_id, list(ids)


async def _require_repositories(db: AsyncSession, project_id: str, ids: list[str], projects: set[str]) -> None:
    readable: set[str] = set()
    if project_id in projects:
        rows = await db.scalars(
            select(CodeRepository).where(CodeRepository.project_id == project_id, CodeRepository.is_active.is_(True))
        )
        readable = {row.id for row in rows if can_read_repository(row)}
    if not readable.issuperset(ids):
        # One answer for an unknown, foreign, inactive and closed repository, and never a result without it.
        raise HTTPException(status_code=404, detail="a named repository is not available in this Workspace")


async def mcp_delivery_trace(
    db: AsyncSession, *, user: User, arguments: dict[str, Any], projects: set[str]
) -> dict[str, Any]:
    # ``projects``: the caller's Workspaces, already narrowed to the grant.
    # Reading the graph does not cover Work, and the answer says whether a work item exists.
    scopes = arguments.get("_grant_scopes") or ()
    # Match the read-only Work route for a verified server turn, confined to its exact workspace.
    turn_read = (
        "read" in scopes and "knowledge:read" in scopes
        and verified_trace_turn.get() == (str(user.id), arguments.get("project_id"))
    )
    if WORK_MCP_SCOPE not in scopes and not turn_read:
        raise HTTPException(status_code=403, detail=f"OAuth grant lacks required scope: {WORK_MCP_SCOPE}")
    key, project_id, ids = _selection(arguments)
    await _require_repositories(db, project_id, ids, projects)

    from .code_intelligence.delivery_trace import get_delivery_trace  # noqa: PLC0415

    return await get_delivery_trace(db, user, workspace_id=project_id, repository_ids=ids, work_item_key=key)


__all__ = ["TraceRepositoryIds", "is_delivery_trace", "mcp_delivery_trace"]
