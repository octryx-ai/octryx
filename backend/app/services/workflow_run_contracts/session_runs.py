"""Which run a chat session follows, and which session is a run's main thread."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import WorkflowRun, WorkflowRunSession
from .lifecycle import ACTIVE_STATUSES, ROLE_MAIN


async def active_run_for_session(db: AsyncSession, session_id: str | None) -> WorkflowRun | None:
    if not session_id:
        return None
    row = (await db.execute(
        select(WorkflowRun)
        .join(WorkflowRunSession, WorkflowRunSession.run_id == WorkflowRun.id)
        .where(WorkflowRunSession.session_id == session_id, WorkflowRunSession.active.is_(True),
               WorkflowRun.status.in_(tuple(ACTIVE_STATUSES)))
        .order_by(WorkflowRunSession.linked_at.desc())
        .limit(1)
    )).scalar_one_or_none()
    return row


async def latest_run_for_session(db: AsyncSession, session_id: str | None) -> WorkflowRun | None:
    # Whatever its status: a run of platform steps only can finish within the call that started it.
    if not session_id:
        return None
    return (await db.execute(
        select(WorkflowRun).join(WorkflowRunSession, WorkflowRunSession.run_id == WorkflowRun.id)
        .where(WorkflowRunSession.session_id == session_id).order_by(WorkflowRunSession.linked_at.desc()).limit(1)
    )).scalar_one_or_none()


async def main_session_id(db: AsyncSession, run: WorkflowRun) -> str | None:
    return (await db.execute(
        select(WorkflowRunSession.session_id)
        .where(WorkflowRunSession.run_id == run.id, WorkflowRunSession.role == ROLE_MAIN,
               WorkflowRunSession.active.is_(True))
        .order_by(WorkflowRunSession.linked_at.desc())
        .limit(1)
    )).scalar_one_or_none()


async def run_for_session(db: AsyncSession, session_id: str) -> WorkflowRun | None:
    return (await db.execute(
        select(WorkflowRun)
        .join(WorkflowRunSession, WorkflowRunSession.run_id == WorkflowRun.id)
        .where(WorkflowRunSession.session_id == session_id, WorkflowRunSession.active.is_(True))
        .order_by(WorkflowRunSession.linked_at.desc())
        .limit(1)
    )).scalar_one_or_none()


__all__ = ["run_for_session", "active_run_for_session", "latest_run_for_session", "main_session_id"]
