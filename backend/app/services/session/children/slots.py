"""A parent's child slots: which children hold one, and starting queued children while ``children.max_parallel``
allows. Starts for one parent are serialized by a row lock on the parent."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ....models import Approval, Project, Session
from .limits import (
    CHILD_TASK_KEY,
    ORIGIN_CHILD,
    READ_ONLY_MODE,
    STATE_CANCELLED,
    STATE_NEEDS_CONFIGURATION,
    STATE_QUEUED,
    STATE_REFUSED,
    STATE_RUNNING,
    STATE_STARTING,
    max_parallel,
)

_STARTING_PARENTS = "children_starting_parents"


def child_task(session: Session | None) -> dict[str, Any] | None:
    task = (session.metadata_ or {}).get(CHILD_TASK_KEY) if session is not None and session.origin == ORIGIN_CHILD \
        else None
    return task if isinstance(task, dict) else None


def task_state(session: Session) -> str:
    return str((child_task(session) or {}).get("state") or "")


def set_task(child: Session, **changes: Any) -> None:
    child.metadata_ = {**(child.metadata_ or {}), CHILD_TASK_KEY: {**(child_task(child) or {}), **changes}}


async def children_of(db: AsyncSession, parent_id: str, *, fresh: bool = False) -> list[Session]:
    query = select(Session).where(Session.parent_session_id == parent_id, Session.origin == ORIGIN_CHILD)
    rows = await db.execute(query.execution_options(populate_existing=True) if fresh else query)
    children = [child for child in rows.scalars().all() if child_task(child) is not None]
    # One call's children share their start time: its task order decides.
    return sorted(children, key=lambda child: (child.started_at, int((child_task(child) or {}).get("index") or 0)))


async def locked_parent(db: AsyncSession, parent_id: str) -> Session | None:
    return await db.get(Session, parent_id, with_for_update=True, populate_existing=True)


async def workspace_config(db: AsyncSession, parent: Session) -> Any:
    project = await db.get(Project, parent.project_id) if parent.project_id else None
    return project.config if project is not None else {}


async def limit_for(db: AsyncSession, parent: Session) -> int | None:
    return max_parallel(await workspace_config(db, parent))


async def waits_for_approval(db: AsyncSession, session_id: str) -> bool:
    pending = await db.execute(select(Approval.id).where(Approval.session_id == session_id,
                                                         Approval.status == "pending").limit(1))
    return pending.scalar_one_or_none() is not None


async def holds_slot(db: AsyncSession, child: Session) -> bool:
    # The job decides, not the recorded state: a stop or a lost runner ends a job without ending the task.
    from ...devices.job_state import BUSY_STATUSES
    from ...devices.jobs import thread_job

    state = task_state(child)
    if state == STATE_STARTING:
        return True
    if state != STATE_RUNNING:
        return False
    job = await thread_job(db, child.id)
    return (job is not None and job.status in BUSY_STATUSES) or await waits_for_approval(db, child.id)


async def _taken(db: AsyncSession, children: list[Session]) -> int:
    return sum([await holds_slot(db, child) for child in children])


async def _start(db: AsyncSession, child: Session, user_id: str) -> None:
    from ...devices.agent_runtime import POOL_TARGET
    from ...devices.chat_turn import DeviceTurnRefusal, start_device_turn
    from ...workflow_runs.octryx.turn_offered import offered_after_commit
    from .prompts import child_prompt

    task = child_task(child) or {}
    target = {**POOL_TARGET, **({"permission_mode": READ_ONLY_MODE} if task.get("read_only") else {})}
    started = await start_device_turn(db, user_id=user_id, prompt=child_prompt(task), target=target,
                                      session_id=child.id, wait_for_runner=True)
    if isinstance(started, DeviceTurnRefusal):
        set_task(child, state=STATE_REFUSED, reason=f"{started.state}/{started.reason}")
        return
    set_task(child, state=STATE_RUNNING, job_id=started.job_id)
    await offered_after_commit(db, started.job_id)


def child_resume_mode(session: Session | None) -> str | None:
    # None: a cancelled child never resumes. A read-only child resumes in plan mode, like it started.
    task = child_task(session)
    if task is None:
        return ""
    if task.get("state") == STATE_CANCELLED:
        return None
    return READ_ONLY_MODE if task.get("read_only") else ""


async def start_queued(db: AsyncSession, parent_id: str, *, user_id: str) -> None:
    starting = db.info.setdefault(_STARTING_PARENTS, set())
    if parent_id in starting:
        return  # a start of this parent is in flight further up this transaction (dispatch's own sweeps)
    starting.add(parent_id)
    try:
        from ...operations.emergency_stop import new_starts_held

        parent = await locked_parent(db, parent_id)
        if parent is None or await new_starts_held(db, parent.project_id):
            return  # an emergency stop holds every new start; the queued children stay queued
        children = await children_of(db, parent.id, fresh=True)
        limit = await limit_for(db, parent)
        for child in children:
            if task_state(child) != STATE_QUEUED:
                continue
            if limit is None:
                set_task(child, state=STATE_NEEDS_CONFIGURATION, reason="children_config_invalid")
                continue
            if await _taken(db, children) >= limit:
                break
            set_task(child, state=STATE_STARTING)
            await _start(db, child, user_id)
    finally:
        starting.discard(parent_id)


__all__ = [
    "child_resume_mode",
    "child_task",
    "children_of",
    "holds_slot",
    "limit_for",
    "locked_parent",
    "set_task",
    "start_queued",
    "task_state",
    "waits_for_approval",
    "workspace_config",
]
