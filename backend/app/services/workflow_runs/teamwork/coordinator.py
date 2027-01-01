"""The board wakes the coordinator while its items run."""

from __future__ import annotations

import logging
from typing import Any

from octryx_workflow import TurnHandle
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ....models import Session, WorkflowRun
from ..records import record_event
from ..states import STATUS_PAUSED, STATUS_RUNNING, STATUS_WAITING
from . import WORK_KEY, work_of

logger = logging.getLogger(__name__)

WAKE_KEY = "coordinator_wake"  # {"pending": [message ids], "woken": [message ids], "job_id", "at"}
EVENT_WOKEN = "coordinator_woken"
EVENT_WAKE_REFUSED = "coordinator_wake_refused"


def at_parallel_work(run: WorkflowRun) -> bool:
    work = work_of(run)
    return (run.status == STATUS_RUNNING and bool(work.get("node_id"))
            and run.current_node_id == work.get("node_id") and not work.get("route"))


async def coordinator_hash(db: AsyncSession, run: WorkflowRun) -> str | None:
    work = work_of(run)
    if work.get("coordinator_hash"):
        return str(work["coordinator_hash"])
    session_id = work.get("coordinator_session_id")
    session = await db.get(Session, str(session_id)) if session_id else None
    from ...agent_gateway.presence import session_key_hash
    from ...gateway_contract.agent import SESSION_KEY_METADATA

    key = str(dict(session.metadata_ or {}).get(SESSION_KEY_METADATA) or "") if session is not None else ""
    return session_key_hash(key) if key else None


async def fill_coordinator_hash(db: AsyncSession, run: WorkflowRun) -> str | None:
    value = await coordinator_hash(db, run)
    work = work_of(run)
    if value and work and work.get("coordinator_hash") != value:
        run.context = {**dict(run.context or {}), WORK_KEY: {**work, "coordinator_hash": value}}
    return value


async def _run_of_coordinator(db: AsyncSession, project_id: str, agent_hash: str) -> WorkflowRun | None:
    runs = (await db.execute(select(WorkflowRun).where(
        WorkflowRun.project_id == project_id, WorkflowRun.status == STATUS_RUNNING))).scalars().all()
    for run in runs:
        if at_parallel_work(run) and await coordinator_hash(db, run) == agent_hash:
            return run
    return None


def _wake(run: WorkflowRun) -> dict[str, Any]:
    value = dict(run.context or {}).get(WAKE_KEY)
    return dict(value) if isinstance(value, dict) else {}


def _set_wake(run: WorkflowRun, wake: dict[str, Any]) -> None:
    run.context = {**dict(run.context or {}), WAKE_KEY: wake}


async def board_posted(db: AsyncSession, message: Any) -> str | None:
    # Never fails the post.
    if not message.to_agent_hash or message.author_agent_hash == message.to_agent_hash:
        return None
    try:
        run = await _run_of_coordinator(db, message.project_id, message.to_agent_hash)
        if run is None:
            return None
        from ..records import lock_run

        run = await lock_run(db, run)
        wake = _wake(run)
        if message.id in (wake.get("pending") or []) or message.id in (wake.get("woken") or []):
            return None
        _set_wake(run, {**wake, "pending": [*(wake.get("pending") or []), message.id]})
        await fill_coordinator_hash(db, run)
        return await start_pending_wake(db, run)
    except Exception:  # noqa: BLE001 - the message stands; the coordinator reads it at the next replan
        logger.exception("teamwork: coordinator wake for board message %s failed", getattr(message, "id", "?"))
        return None


def _prompt(run: WorkflowRun, message_ids: list[str]) -> str:
    work = work_of(run)
    open_items = [key for key, item in dict(work.get("items") or {}).items()
                  if dict(item).get("status") not in ("merged",)]
    from ..run_texts import run_text

    return run_text("coordinator.board", run_id=run.id, messages=", ".join(message_ids),
                    open_items=", ".join(open_items) or "none")


async def start_pending_wake(db: AsyncSession, run: WorkflowRun) -> str | None:
    # The caller claimed the run (``lock_run``): two reports never start two turns for the same messages.
    wake = _wake(run)
    pending = [str(value) for value in wake.get("pending") or []]
    if not pending:
        return None
    if not at_parallel_work(run):
        if run.status in (STATUS_PAUSED, STATUS_WAITING):
            return None  # held, not over: the messages wait until the run goes on
        _set_wake(run, {**wake, "pending": []})
        return None
    from app.services.devices.job_state import ACTIVE_STATUSES

    from ...devices.jobs import thread_job
    from ..octryx.continuation_marker import _device_target
    from .coordinator_turn import current_thread, undelivered

    thread = await current_thread(db, run)
    target = _device_target(thread)
    if target is None:
        _set_wake(run, {**wake, "pending": []})
        return None
    fresh = await undelivered(db, run, thread, pending)
    if fresh != pending:
        delivered = pending[:len(pending) - len(fresh)]
        wake = {**wake, "pending": fresh, "woken": [*(wake.get("woken") or []), *delivered]}
        _set_wake(run, wake)
        if not fresh:
            return None
    busy = await thread_job(db, thread.id)
    if busy is not None:
        await db.refresh(busy)
        if busy.status in ACTIVE_STATUSES:
            return None  # deferred: starts when that job ends (main_turn_ended)
    try:
        # The job and the record that its messages were sent stand or fall together.
        async with db.begin_nested():
            return await _dispatch(db, run, thread, target, wake, fresh)
    except Exception:
        await db.refresh(run)
        await db.refresh(thread)
        raise


async def _dispatch(db: AsyncSession, run: WorkflowRun, thread: Session, target: dict[str, Any],
                    wake: dict[str, Any], pending: list[str]) -> str | None:
    from ....time_utils import utc_now
    from ..octryx.turn_offered import offered_after_commit
    from ..run_texts import run_texts
    from .coordinator_turn import start_coordinator_turn

    async with run_texts(db, run):
        prompt = _prompt(run, pending)
    node_id = run.current_node_id
    started, resumed = await start_coordinator_turn(db, run, thread, target, prompt=prompt,
                                                    newest_message_id=pending[-1])
    if not isinstance(started, TurnHandle):
        # Offline, paused or refused: the messages wait; the next post or job end tries again.
        record_event(db, run, EVENT_WAKE_REFUSED, node_id=node_id, detail={"reason": started.reason,
                                                                             "message_ids": pending})
        return None
    _set_wake(run, {"pending": [], "woken": [*(wake.get("woken") or []), *pending], "job_id": started.job_id,
                    "at": utc_now().isoformat()})
    record_event(db, run, EVENT_WOKEN, node_id=node_id, detail={"job_id": started.job_id, "message_ids": pending,
                                                                "resumed": resumed})
    await offered_after_commit(db, started.job_id)
    return started.job_id


async def main_turn_ended(db: AsyncSession, session_id: str) -> str | None:
    from ..records import active_run_for_session, lock_run

    run = await active_run_for_session(db, session_id)
    if run is None or not _wake(run).get("pending"):
        return None
    return await start_pending_wake(db, await lock_run(db, run))


__all__ = ["EVENT_WOKEN", "WAKE_KEY", "at_parallel_work", "board_posted", "coordinator_hash",
           "fill_coordinator_hash", "main_turn_ended", "start_pending_wake"]
