"""Hold a workflow phase whose turn finished after its run was paused as interrupted."""

from __future__ import annotations

import logging
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import TaskRun, WorkflowRun, WorkflowRunEvent
from .limits import pause_run
from .records import WorkflowRunError, active_run_for_session, lock_run, main_session_id
from .restart_interruption import INTERRUPTED_BY_RESTART
from .states import EVENT_NODE_ENTERED, PAUSE_NEEDS_INPUT, STATUS_PAUSED

logger = logging.getLogger(__name__)

CODE_FINISHED_LATE = "phase_turn_finished_late"
# Not a way to go on: continuing is refused, because every known one would run the phase again or skip its checks.
RESUME_NEEDS_CLARIFICATION = "needs_clarification"
MESSAGE = (
    "This phase's agent turn finished after the platform had recorded it as interrupted. Its result is stored on the "
    "Action run, but the phase's checks did not judge it, and running the phase again could repeat its external "
    "changes. Review the result, then change the plan or abort the run."
)


def _interrupted(run: WorkflowRun | None) -> bool:
    if run is None or run.status != STATUS_PAUSED:
        return False
    return dict(dict(run.node_state or {}).get("pause") or {}).get("code") == INTERRUPTED_BY_RESTART


async def _entered_again(db: AsyncSession, run: WorkflowRun, since: datetime) -> bool:
    return await db.scalar(
        select(WorkflowRunEvent.id).where(
            WorkflowRunEvent.run_id == run.id, WorkflowRunEvent.kind == EVENT_NODE_ENTERED,
            WorkflowRunEvent.created_at > since,
        ).limit(1)
    ) is not None


async def hold_finished_phase(db: AsyncSession, task_run: TaskRun, *, interrupted_at: datetime) -> None:
    run = await active_run_for_session(db, task_run.session_id)
    if not _interrupted(run) or await main_session_id(db, run) != task_run.session_id:
        return
    try:
        run = await lock_run(db, run)
    except WorkflowRunError as exc:
        if exc.code == "run_busy":
            raise  # the settlement is tried again
        logger.warning("late_phase_not_held", extra={"workflow_run_id": run.id, "reason": exc.code})
        return
    if not _interrupted(run) or await _entered_again(db, run, interrupted_at):
        return
    await pause_run(db, run, reason=PAUSE_NEEDS_INPUT, actor_id=None, detail={
        "message": MESSAGE, "code": CODE_FINISHED_LATE, "task_run_id": task_run.id,
        "resume": {"kind": RESUME_NEEDS_CLARIFICATION, "node_id": run.current_node_id},
    })


__all__ = ["hold_finished_phase"]
