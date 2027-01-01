"""Helpers for explicit user-triggered chat session stop flows."""

from __future__ import annotations

import logging

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import Session, TaskRun
from ..session_contracts.turn_end import UnfinishedTurnHandler, report_unfinished_turn
from ..session_workspace.workspace import get_session_workspace_root
from ..session_workspace.workspace_sync import sync_workspace_full
from .run_state import RUN_STATUS_STOPPED, set_session_run_state
from .task_cancellation import cancel_active_run

logger = logging.getLogger(__name__)


async def finalize_user_stopped_session(
    db: AsyncSession,
    *,
    session: Session,
    on_turn_unfinished: UnfinishedTurnHandler,
) -> None:
    if str(session.status or "").strip().lower() == "running":
        session.status = "active"

    metadata = dict(session.metadata_ or {})
    metadata["last_stop_reason"] = "user_cancelled"
    metadata.pop("current_turn_started_at", None)
    metadata.pop("run_started_at", None)
    session.metadata_ = metadata
    set_session_run_state(session, RUN_STATUS_STOPPED, "user_cancelled")
    # A user-stopped coding agent must not leave its pipeline run "running".
    await report_unfinished_turn(
        db, on_turn_unfinished, session_id=session.id, run_status=RUN_STATUS_STOPPED, reason="user_cancelled"
    )
    try:
        workspace_root = await get_session_workspace_root(db, session.id, create=False)
        sync_result = await sync_workspace_full(
            db=db,
            session_id=session.id,
            workspace_root=workspace_root,
            reason="user_stopped",
        )
        if sync_result.get("status") == "error":
            logger.warning("Session workspace stop sync failed", extra={"session_id": session.id, "sync": sync_result})
    except Exception:
        logger.exception("Failed to run session workspace stop sync", extra={"session_id": session.id})

    linked_task_run = await _load_linked_task_run(db, session=session, metadata=metadata)
    if linked_task_run is None:
        return

    await cancel_active_run(db, linked_task_run, session_id=session.id)


async def _load_linked_task_run(
    db: AsyncSession,
    *,
    session: Session,
    metadata: dict,
) -> TaskRun | None:
    task_run_id = str(metadata.get("task_run_id") or "").strip()
    if task_run_id:
        task_run = await db.get(TaskRun, task_run_id)
        if task_run is not None:
            return task_run

    return (
        (
            await db.execute(
                select(TaskRun)
                .where(TaskRun.session_id == session.id)
                .order_by(TaskRun.started_at.desc(), TaskRun.id.desc())
                .limit(1)
            )
        )
        .scalars()
        .first()
    )


__all__ = ["finalize_user_stopped_session"]
