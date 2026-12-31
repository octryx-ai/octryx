"""The coordinator's board turn: its rights and binding are read again at the start, never assumed from the post."""

from __future__ import annotations

from typing import Any

from octryx_workflow import TurnHandle, TurnRefused
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ....models import Message, Session, User, UserDevice, WorkflowRun
from . import work_of

PROVENANCE = "teamwork_coordinator_wake"


async def current_thread(db: AsyncSession, run: WorkflowRun) -> Session | None:
    from ..records import main_session_id

    # Claiming the run may have waited for another transaction: objects loaded before it can be out of date.
    await db.flush()
    thread_id = await main_session_id(db, run)
    thread = await db.get(Session, thread_id, populate_existing=True) if thread_id else None
    if thread is not None:
        await db.get(User, thread.user_id, populate_existing=True)
    return thread


async def undelivered(db: AsyncSession, run: WorkflowRun, thread: Session, pending: list[str]) -> list[str]:
    # The chat keeps each wake's prompt under its key, so a replay is known even when the run's wake state was lost.
    prefix = f"{PROVENANCE}:{run.id}:"
    keys = (await db.execute(select(Message.idempotency_key).where(
        Message.session_id == thread.id, Message.idempotency_key.startswith(prefix, autoescape=True)))).scalars()
    sent = {key.removeprefix(prefix).split(":")[0] for key in keys}
    last = max((index for index, value in enumerate(pending) if value in sent), default=-1)
    return pending[last + 1:]  # a wake is keyed by its newest message and carried every one before it


async def _binding_refusal(db: AsyncSession, run: WorkflowRun, thread: Session, target: dict[str, Any]) -> str:
    from ..runtime_target.device_wait import REASON_FOLDER_BUSY
    from ..runtime_target.folder_lock import folder_holder
    from ..runtime_target.send_guard import send_refusal
    from ..runtime_target.target import stored_target

    stored = stored_target(run) or {}
    # The pool may move a run to another runner; the device gate checks that runner itself.
    if not stored.get("pool"):
        refusal = await send_refusal(db, session_id=thread.id, device_target=target)
        if refusal is not None:
            return str(refusal["reason"])
    if await folder_holder(db, stored or target, run_id=run.id) is not None:
        return REASON_FOLDER_BUSY
    return ""


async def _resumed_session(db: AsyncSession, run: WorkflowRun, target: dict[str, Any]) -> str:
    from ..octryx.phase_sessions import _node_session, _pass_session, _session_here

    plan_node = str(work_of(run).get("plan_node") or "")
    entry = _node_session(run, plan_node)
    if not entry:
        last = await _pass_session(db, run)
        entry = last if last is not None and last.get("node_id") == plan_node else {}
    return await _session_here(db, entry, target)


async def start_coordinator_turn(db: AsyncSession, run: WorkflowRun, thread: Session, target: dict[str, Any], *,
                                 prompt: str, newest_message_id: str) -> tuple[TurnHandle | TurnRefused, bool]:
    from ..graph import graph_for_run
    from ..octryx.run_turn import start_run_turn
    from ..runtime_target.adapter import start_turn

    if reason := await _binding_refusal(db, run, thread, target):
        return TurnRefused(reason), False
    if target.get("device_id"):
        await db.get(UserDevice, str(target["device_id"]), populate_existing=True)
    nodes = (await graph_for_run(db, run)).nodes
    node = nodes.get(str(work_of(run).get("plan_node") or "")) or nodes[str(run.current_node_id)]
    resumed = False

    async def start(turn_target: dict[str, Any], suffix: str) -> TurnHandle | TurnRefused:
        nonlocal resumed
        resume = await _resumed_session(db, run, turn_target)
        resumed = bool(resume)
        return await start_turn(
            db, run, thread, prompt=prompt, target=turn_target, resume_session_id=resume,
            idempotency_key=f"{PROVENANCE}:{run.id}:{newest_message_id}{suffix}"[:100])

    started, _target = await start_run_turn(db, run, node, thread, target, start)
    return started, resumed


__all__ = ["PROVENANCE", "current_thread", "start_coordinator_turn", "undelivered"]
