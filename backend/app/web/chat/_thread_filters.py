"""The conditions every thread query shares: the caller's own top-level threads, in Workspaces the caller sees."""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import Message, User
from ...models import Session as AgentSession
from ...models.session.session import CHAT_SIDEBAR_ORIGINS
from ._thread_visibility import visible_thread_project_ids

__all__ = [
    "active_top_level_filter",
    "archived_top_level_filter",
    "project_group_filter",
    "thread_visibility_clause",
]


def _sidebar_thread_filter() -> tuple[Any, ...]:
    # A chat with neither a title nor a user message (a failed first send) is not listed: it would only render as an
    # empty row.
    has_user_message = (
        select(Message.id).where(Message.session_id == AgentSession.id, Message.role == "user").exists()
    )
    return (
        AgentSession.origin.in_(CHAT_SIDEBAR_ORIGINS),
        or_(func.coalesce(AgentSession.metadata_["title"].as_string(), "") != "", has_user_message),
    )


def active_top_level_filter(user: User) -> tuple[Any, ...]:
    return (
        AgentSession.user_id == user.id,
        AgentSession.parent_session_id.is_(None),
        or_(AgentSession.status.is_(None), AgentSession.status != "archived"),
        *_sidebar_thread_filter(),
    )


def archived_top_level_filter(user: User) -> tuple[Any, ...]:
    return (
        AgentSession.user_id == user.id,
        AgentSession.parent_session_id.is_(None),
        AgentSession.status == "archived",
        *_sidebar_thread_filter(),
    )


def project_group_filter(project_id: str | None) -> Any:
    normalized = str(project_id or "").strip()
    if normalized:
        return AgentSession.project_id == normalized
    return AgentSession.project_id.is_(None)


# None: the caller sees no thread at all, so the caller of this clause answers empty without a query.
async def thread_visibility_clause(db: AsyncSession, *, user: User) -> Any | None:
    project_ids, admin = await visible_thread_project_ids(db, user=user)
    clauses: list[Any] = []
    if project_ids:
        clauses.append(AgentSession.project_id.in_(project_ids))
    if admin:
        clauses.append(AgentSession.project_id.is_(None))
    return or_(*clauses) if clauses else None
