"""Server-side thread selection for the chat sidebar: scope resolution for bulk actions, counts and the archive."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import Session as AgentSession
from ...models import User
from ._thread_filters import (
    active_top_level_filter,
    archived_top_level_filter,
    project_group_filter,
    thread_visibility_clause,
)
from ._thread_search import thread_search_clause

__all__ = [
    "MAX_BULK_IDS",
    "ThreadScope",
    "count_archived_threads",
    "count_thread_scope",
    "load_archived_threads",
    "resolve_thread_targets",
]

MAX_BULK_IDS = 5000


@dataclass(slots=True)
class ThreadScope:
    project_id: str = ""
    query: str = ""
    as_of: datetime | None = None
    except_ids: list[str] = field(default_factory=list)


def _naive_utc(value: datetime | None) -> datetime | None:
    if value is None or value.tzinfo is None:
        return value
    return value.astimezone(UTC).replace(tzinfo=None)


def _scope_clause(scope: ThreadScope) -> Any:
    clauses = [project_group_filter(scope.project_id)]
    search = thread_search_clause(scope.query)
    if search is not None:
        clauses.append(search)
    as_of = _naive_utc(scope.as_of)
    if as_of is not None:
        clauses.append(AgentSession.started_at <= as_of)
    except_ids = [str(item) for item in scope.except_ids if str(item or "").strip()]
    if except_ids:
        clauses.append(AgentSession.id.not_in(except_ids))
    return and_(*clauses)


async def resolve_thread_targets(
    db: AsyncSession,
    *,
    user: User,
    ids: list[str],
    scopes: list[ThreadScope],
    archived: bool = False,
) -> tuple[list[AgentSession], list[str]]:
    # Only the caller's own, visible top-level threads.
    visibility = await thread_visibility_clause(db, user=user)
    requested_ids = list(dict.fromkeys(str(item) for item in ids if str(item or "").strip()))
    if visibility is None:
        return [], requested_ids
    base = archived_top_level_filter(user) if archived else active_top_level_filter(user)
    selectors: list[Any] = []
    if requested_ids:
        selectors.append(AgentSession.id.in_(requested_ids))
    if not archived:
        selectors.extend(_scope_clause(scope) for scope in scopes)
    if not selectors:
        return [], []
    sessions = (
        await db.execute(
            select(AgentSession)
            .where(*base, visibility, or_(*selectors))
            .order_by(AgentSession.started_at.desc(), AgentSession.id.desc())
            .limit(MAX_BULK_IDS)
        )
    ).scalars().all()
    found = {session.id for session in sessions}
    return list(sessions), [item for item in requested_ids if item not in found]


async def _count_threads(db: AsyncSession, *conditions: Any) -> int:
    return int((await db.execute(select(func.count(AgentSession.id)).where(*conditions))).scalar_one() or 0)


async def count_thread_scope(db: AsyncSession, *, user: User, scope: ThreadScope) -> int:
    visibility = await thread_visibility_clause(db, user=user)
    if visibility is None:
        return 0
    return await _count_threads(db, *active_top_level_filter(user), visibility, _scope_clause(scope))


async def count_archived_threads(db: AsyncSession, *, user: User) -> int:
    visibility = await thread_visibility_clause(db, user=user)
    if visibility is None:
        return 0
    return await _count_threads(db, *archived_top_level_filter(user), visibility)


async def load_archived_threads(db: AsyncSession, *, user: User, offset: int, limit: int) -> list[AgentSession]:
    visibility = await thread_visibility_clause(db, user=user)
    if visibility is None:
        return []
    return list(
        (
            await db.execute(
                select(AgentSession)
                .where(*archived_top_level_filter(user), visibility)
                .order_by(AgentSession.last_activity_at.desc(), AgentSession.id.desc())
                .offset(max(0, offset))
                .limit(max(1, min(limit, 100)))
            )
        ).scalars().all()
    )
