"""The selected-session view: what the chat needs to switch to one thread, without the workspace bootstrap. Its keys
come from the bootstrap's own builder, so both payloads agree field by field."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import Session as AgentSession
from ...models import User
from ._runtime_selection import AUTOMATIC_RUNTIME_LABEL, resolve_chat_runtime_selection
from ._selected_session import SelectedThreadRows
from ._selected_view_fields import build_selected_view_fields
from ._thread_groups import build_chat_thread_groups
from ._thread_order import sort_datetime_value
from ._thread_pages import load_descendant_sessions
from ._thread_rows import build_chat_thread_rows
from .thread_lookup import resolve_root_session

__all__ = ["build_chat_session_view"]


async def _load_thread_tree(db: AsyncSession, *, user: User, session: AgentSession) -> list[AgentSession]:
    # Owner-scoped.
    root = await resolve_root_session(db, session) or session
    descendants = await load_descendant_sessions(db, user=user, top_level_session_ids={root.id})
    sessions_by_id = {item.id: item for item in [session, *descendants]}
    if root.user_id == user.id:
        sessions_by_id[root.id] = root
    return sorted(
        sessions_by_id.values(), key=lambda item: sort_datetime_value(item.last_activity_at), reverse=True
    )


async def _load_thread_rows(db: AsyncSession, *, user: User, session: AgentSession) -> SelectedThreadRows:
    row_payload = await build_chat_thread_rows(
        db,
        sessions=await _load_thread_tree(db, user=user, session=session),
        selected_session=session,
        automatic_runtime_label=AUTOMATIC_RUNTIME_LABEL,
    )
    active_rows: list[dict[str, Any]] = []
    archived_rows: list[dict[str, Any]] = []
    for row in row_payload.rows:
        is_archived = str(row.get("status") or "").strip().lower() == "archived"
        (archived_rows if is_archived else active_rows).append(row)
    groups = build_chat_thread_groups(active_session_rows=active_rows, archived_session_rows=archived_rows)
    selected_row = row_payload.selected_row
    return SelectedThreadRows(
        # The view loads no sidebar, so an ordinal within this one tree would be wrong.
        selected_row={**selected_row, "thread_number": 0} if selected_row else None,
        top_level_active_rows=groups.top_level_active_rows,
        task_run_map=row_payload.task_run_map,
        latest_task_run_by_session_id=row_payload.latest_task_run_by_session_id,
    )


async def build_chat_session_view(db: AsyncSession, *, user: User, session_id: str) -> dict[str, Any]:
    # A missing or foreign id is reported, not swapped.
    session = (
        await db.execute(select(AgentSession).where(AgentSession.id == session_id, AgentSession.user_id == user.id))
    ).scalar_one_or_none()
    threads = await _load_thread_rows(db, user=user, session=session) if session else SelectedThreadRows()
    return await build_selected_view_fields(
        db,
        user=user,
        selected_session=session,
        selection=await resolve_chat_runtime_selection(db, user=user, selected_session=session),
        threads=threads,
        requested_session_missing=session is None,
    )
