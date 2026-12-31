"""The task a child session records, and a parent's children. Starting, queueing and cancelling them is the session
engine's job (``session.children``)."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import Session
from .child_limits import CHILD_TASK_KEY, ORIGIN_CHILD, READ_ONLY_MODE, STATE_CANCELLED


def child_task(session: Session | None) -> dict[str, Any] | None:
    task = (session.metadata_ or {}).get(CHILD_TASK_KEY) if session is not None and session.origin == ORIGIN_CHILD \
        else None
    return task if isinstance(task, dict) else None


def task_state(session: Session) -> str:
    return str((child_task(session) or {}).get("state") or "")


def set_task(child: Session, **changes: Any) -> None:
    child.metadata_ = {**(child.metadata_ or {}), CHILD_TASK_KEY: {**(child_task(child) or {}), **changes}}


async def child_stopped(db: AsyncSession, session_id: str, reason: str) -> None:
    child = await db.get(Session, session_id)
    if child_task(child) is not None:
        set_task(child, stopped=reason)


async def children_of(db: AsyncSession, parent_id: str, *, fresh: bool = False) -> list[Session]:
    query = select(Session).where(Session.parent_session_id == parent_id, Session.origin == ORIGIN_CHILD)
    rows = await db.execute(query.execution_options(populate_existing=True) if fresh else query)
    children = [child for child in rows.scalars().all() if child_task(child) is not None]
    # One call's children share their start time: its task order decides.
    return sorted(children, key=lambda child: (child.started_at, int((child_task(child) or {}).get("index") or 0)))


def child_resume_mode(session: Session | None) -> str | None:
    # None: a cancelled child never resumes. A read-only child resumes in plan mode, like it started.
    task = child_task(session)
    if task is None:
        return ""
    if task.get("state") == STATE_CANCELLED:
        return None
    return READ_ONLY_MODE if task.get("read_only") else ""


__all__ = ["child_resume_mode", "child_stopped", "child_task","children_of", "set_task", "task_state"]
