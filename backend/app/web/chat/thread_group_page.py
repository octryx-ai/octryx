"""The chat sidebar's lists: one page of a Workspace group, the search groups and the archive."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ...models import User
from ...services.runtime_options import list_chat_runtime_options
from ._runtime_selection import AUTOMATIC_RUNTIME_LABEL
from ._thread_pages import (
    CHAT_THREAD_GROUP_PAGE_SIZE,
    count_chat_thread_groups,
    load_chat_thread_group_page,
    load_descendant_sessions,
    serialize_thread_group_page,
    thread_page_limit,
)
from ._thread_payload import serialize_thread_row
from ._thread_rows import build_chat_thread_rows
from .thread_scope import count_archived_threads, load_archived_threads

__all__ = [
    "CHAT_THREAD_GROUP_PAGE_SIZE",
    "build_archived_thread_page",
    "build_thread_group_page",
    "build_thread_search_groups",
]


async def _load_group_rows(
    db: AsyncSession, *, user: User, project_id: str, offset: int, limit: int, query: str
) -> list[dict[str, Any]]:
    top_level_sessions = await load_chat_thread_group_page(
        db, user=user, project_id=project_id, offset=offset, limit=limit, query=query
    )
    descendant_sessions = await load_descendant_sessions(
        db, user=user, top_level_session_ids={session.id for session in top_level_sessions}
    )
    runtime_label_by_id = {option["value"]: option["label"] for option in await list_chat_runtime_options(db)}
    row_payload = await build_chat_thread_rows(
        db,
        sessions=[*top_level_sessions, *descendant_sessions],
        selected_session=None,
        automatic_runtime_label=runtime_label_by_id.get("", AUTOMATIC_RUNTIME_LABEL),
    )
    return [row for row in row_payload.rows if str(row.get("status") or "").strip().lower() != "archived"]


async def build_thread_group_page(
    db: AsyncSession,
    *,
    user: User,
    project_id: str,
    offset: int = 0,
    limit: int = CHAT_THREAD_GROUP_PAGE_SIZE,
    query: str = "",
    group_counts: dict[str, int] | None = None,
) -> dict[str, Any]:
    group_id = str(project_id or "").strip()
    page_offset = max(0, int(offset or 0))
    page_size = thread_page_limit(limit)
    counts = group_counts if group_counts is not None else await count_chat_thread_groups(db, user=user, query=query)
    rows = (
        await _load_group_rows(db, user=user, project_id=group_id, offset=page_offset, limit=page_size, query=query)
        if group_id in counts
        else []
    )
    fallback_name = "" if group_id else "No project"
    return serialize_thread_group_page(
        project_id=group_id,
        project_name=str((rows[0].get("project_name") if rows else fallback_name) or ""),
        active_session_rows=rows,
        total_count=int(counts.get(group_id, 0)),
        offset=page_offset,
        page_size=page_size,
    )


async def build_thread_search_groups(
    db: AsyncSession,
    *,
    user: User,
    query: str,
    limit: int = CHAT_THREAD_GROUP_PAGE_SIZE,
) -> list[dict[str, Any]]:
    counts = await count_chat_thread_groups(db, user=user, query=query)
    groups = [
        await build_thread_group_page(
            db, user=user, project_id=project_id, limit=limit, query=query, group_counts=counts
        )
        for project_id, count in counts.items()
        if count > 0
    ]
    return sorted(groups, key=lambda group: (group["projectId"] != "", str(group["projectName"]).lower()))


async def build_archived_thread_page(db: AsyncSession, *, user: User, offset: int, limit: int) -> dict[str, Any]:
    total = await count_archived_threads(db, user=user)
    sessions = await load_archived_threads(db, user=user, offset=offset, limit=limit)
    row_payload = await build_chat_thread_rows(
        db, sessions=sessions, selected_session=None, automatic_runtime_label=""
    )
    next_offset = max(0, offset) + len(sessions)
    return {
        "total": total,
        "threads": [serialize_thread_row(row) for row in row_payload.rows],
        "nextOffset": next_offset,
        "hasMore": next_offset < total,
    }
