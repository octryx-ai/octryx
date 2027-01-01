"""The pages of the chat sidebar: counts per Workspace group, one group's threads and their sub-threads."""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import Project, User
from ...models import Session as AgentSession
from ._thread_filters import active_top_level_filter, project_group_filter, thread_visibility_clause
from ._thread_groups import build_chat_thread_groups
from ._thread_payload import serialize_thread_row
from ._thread_search import thread_search_clause
from ._thread_visibility import visible_thread_project_ids

__all__ = [
    "CHAT_THREAD_GROUP_PAGE_SIZE",
    "count_chat_thread_groups",
    "list_visible_chat_projects",
    "load_chat_thread_group_page",
    "load_descendant_sessions",
    "load_initial_chat_thread_pages",
    "serialize_active_thread_groups",
    "serialize_thread_group_page",
    "thread_page_limit",
]

CHAT_THREAD_GROUP_PAGE_SIZE = 20
MAX_THREAD_PAGE_SIZE = 100


def thread_page_limit(limit: int | None) -> int:
    return max(1, min(int(limit or CHAT_THREAD_GROUP_PAGE_SIZE), MAX_THREAD_PAGE_SIZE))


async def list_visible_chat_projects(db: AsyncSession, *, user: User) -> list[Project]:
    project_ids, _admin = await visible_thread_project_ids(db, user=user)
    if not project_ids:
        return []
    return (
        await db.execute(
            select(Project)
            .where(Project.id.in_(project_ids), Project.is_active.is_(True))
            .order_by(Project.name.asc())
        )
    ).scalars().all()


def _query_filter(query: str) -> tuple[Any, ...]:
    clause = thread_search_clause(query)
    return () if clause is None else (clause,)


async def count_chat_thread_groups(db: AsyncSession, *, user: User, query: str = "") -> dict[str, int]:
    visibility = await thread_visibility_clause(db, user=user)
    if visibility is None:
        return {}
    rows = (
        await db.execute(
            select(AgentSession.project_id, func.count(AgentSession.id))
            .where(*active_top_level_filter(user), visibility, *_query_filter(query))
            .group_by(AgentSession.project_id)
        )
    ).all()
    return {str(project_id or ""): int(count or 0) for project_id, count in rows}


async def load_chat_thread_group_page(
    db: AsyncSession,
    *,
    user: User,
    project_id: str | None,
    offset: int = 0,
    limit: int = CHAT_THREAD_GROUP_PAGE_SIZE,
    query: str = "",
) -> list[AgentSession]:
    visibility = await thread_visibility_clause(db, user=user)
    if visibility is None:
        return []
    return (
        await db.execute(
            select(AgentSession)
            .where(
                *active_top_level_filter(user), project_group_filter(project_id), visibility, *_query_filter(query)
            )
            .order_by(AgentSession.last_activity_at.desc(), AgentSession.id.desc())
            .offset(max(0, int(offset or 0)))
            .limit(thread_page_limit(limit))
        )
    ).scalars().all()


async def load_initial_chat_thread_pages(
    db: AsyncSession,
    *,
    user: User,
    group_counts_by_project_id: dict[str, int],
    page_size: int = CHAT_THREAD_GROUP_PAGE_SIZE,
) -> list[AgentSession]:
    sessions: list[AgentSession] = []
    for project_id in group_counts_by_project_id:
        sessions.extend(await load_chat_thread_group_page(db, user=user, project_id=project_id, limit=page_size))
    return sessions


async def load_descendant_sessions(
    db: AsyncSession,
    *,
    user: User,
    top_level_session_ids: set[str],
) -> list[AgentSession]:
    descendant_sessions: list[AgentSession] = []
    pending_parent_ids = set(top_level_session_ids)
    seen_descendant_ids: set[str] = set()
    while pending_parent_ids:
        direct_children = (
            await db.execute(
                select(AgentSession)
                .where(
                    AgentSession.user_id == user.id,
                    AgentSession.parent_session_id.in_(pending_parent_ids),
                )
                .order_by(AgentSession.started_at.desc(), AgentSession.id.desc())
            )
        ).scalars().all()
        new_children = [child for child in direct_children if child.id not in seen_descendant_ids]
        descendant_sessions.extend(new_children)
        pending_parent_ids = {child.id for child in new_children}
        seen_descendant_ids |= pending_parent_ids
    return descendant_sessions


def serialize_active_thread_groups(
    *,
    active_session_rows: list[dict[str, Any]],
    archived_session_rows: list[dict[str, Any]],
    group_counts_by_project_id: dict[str, int],
    page_size: int = CHAT_THREAD_GROUP_PAGE_SIZE,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    thread_groups = build_chat_thread_groups(
        active_session_rows=active_session_rows,
        archived_session_rows=archived_session_rows,
    )
    groups_by_project_id = {str(group.get("project_id") or ""): group for group in thread_groups.active_chat_groups}
    ordered_counts = sorted(
        group_counts_by_project_id.items(),
        key=lambda item: (
            0 if not item[0] else 1,
            str((groups_by_project_id.get(item[0]) or {}).get("project_name") or item[0]).lower(),
        ),
    )
    serialized_groups: list[dict[str, Any]] = []
    for project_id, total_count in ordered_counts:
        group = groups_by_project_id.get(project_id)
        sessions = group["sessions"] if group else []
        serialized_groups.append(
            {
                "projectId": project_id,
                "projectName": group["project_name"] if group else "No project",
                "sessions": [serialize_thread_row(row) for row in sessions],
                "totalThreadCount": total_count,
                "loadedThreadCount": min(len(sessions), total_count),
                "nextOffset": min(page_size, total_count),
                "hasMore": total_count > page_size,
                "pageSize": page_size,
            }
        )
    return serialized_groups, thread_groups.top_level_active_rows


def serialize_thread_group_page(
    *,
    project_id: str,
    project_name: str,
    active_session_rows: list[dict[str, Any]],
    total_count: int,
    offset: int,
    page_size: int,
) -> dict[str, Any]:
    thread_groups = build_chat_thread_groups(active_session_rows=active_session_rows, archived_session_rows=[])
    group = thread_groups.active_chat_groups[0] if thread_groups.active_chat_groups else {}
    sessions = group.get("sessions") or []
    next_offset = min(max(0, int(offset or 0)) + len(sessions), total_count)
    return {
        "projectId": project_id,
        "projectName": group.get("project_name") or project_name,
        "sessions": [serialize_thread_row(row) for row in sessions],
        "totalThreadCount": total_count,
        "loadedThreadCount": next_offset,
        "nextOffset": next_offset,
        "hasMore": next_offset < total_count,
        "pageSize": page_size,
    }
