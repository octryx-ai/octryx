"""What Allow on a chat's phased start does: the ticket, the Work item, the run (``phased_start``)."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.compatibility.work import ticket_field

from ...finish_write import finish_write
from ...models import Session as AgentSession
from ...models import User, WorkItem
from ..work_item_lookup import items_by_key
from . import ticket_start
from .phased_start import _PLATFORM_TYPE, _text, build_start_draft, update_proposal
from .phased_start_attempt import ATTEMPT, REFUSAL_KEYS, STEP_RUN, claim_retry, interrupted, new_attempt
from .phased_start_messages import _retry_hint, post_answer, refusal_text, started_message

logger = logging.getLogger(__name__)

# The runs a session's phased starts started, by proposal id: the held turn's summary reads "started" from it even
# after a later turn replaced the proposal record.
STARTS_METADATA_KEY = "workflow_proposal_starts"
MAX_RECORDED_STARTS = 20
DECISION_APPLY = "apply"
DECISION_SKIP = "skip"
HELD_MESSAGE_FIELD = "held_message_id"  # the held request's user message: the ticket write plan is bound to it


async def _chosen_target(db: AsyncSession, user: User, start: dict[str, Any]) -> dict[str, Any] | None:
    from ..workflow_runs.runtime_target.target import target_options

    key = _text(start["run_on"].get("chosen")) or _text(start["run_on"].get("default"))
    target = next((option["target"] for option in await target_options(db, user=user) if option["key"] == key), None)
    model = _text(start["run_on"].get("model"))
    if target is not None and model and target.get("kind") == "device":
        # The card's model for a device run (chosen at the chat
        # start); the epic chain passes it on to every story run. Validated again by the run start.
        target = {**target, "model": model}
    return target


async def _new_item(db: AsyncSession, user: User, start: dict[str, Any], ticket: dict[str, Any] | None) -> WorkItem:
    from ..secure_work.platform_items import create_platform_work_item
    from .ticket_start import chat_workspace_item

    item = start["work_item"]
    if item["mode"] == "existing" and item.get("id"):
        found = await chat_workspace_item(db, user, _text(start.get("project_id")), await db.get(WorkItem, item["id"]))
        if found is not None:
            return found
    if item["mode"] == "existing" and item.get("key"):
        return await _linked_item(db, user, start)
    if ticket and ticket.get("key"):
        return await ticket_start.required(start).link(
            db, user=user, project_id=_text(start.get("project_id")), item=item, ticket=ticket
        )
    return await create_platform_work_item(
        db, current_user=user, project_id=_text(start.get("project_id")), title=item["title"] or start["summary"],
        description=item["description"], issue_type=_PLATFORM_TYPE.get(item["type"], item["type"]))


async def _linked_item(db: AsyncSession, user: User, start: dict[str, Any]) -> WorkItem:

    item, project_id = start["work_item"], _text(start.get("project_id"))
    synced = await items_by_key(db, project_id, item["key"])
    if len(synced) == 1:
        return synced[0]
    ticket = {"key": item["key"], "id": None, "project_key": item["key"].rsplit("-", 1)[0],
            "issue_type": item["type_label"]}
    return await ticket_start.required(start).link(db, user=user, project_id=project_id, item=item, ticket=ticket)


async def _session(db: AsyncSession, session_id: str) -> AgentSession:
    session = await db.get(AgentSession, session_id)
    await db.refresh(session)
    return session


async def _keep(db: AsyncSession, session_id: str, progress: dict[str, Any]) -> AgentSession:
    session = await _session(db, session_id)
    update_proposal(session, started=dict(progress))
    await db.commit()
    return session


async def _ticket_step(db: AsyncSession, session_id: str, owner_id: str, start: dict[str, Any],
                     progress: dict[str, Any], approval_id: str | None) -> None:

    field = ticket_field(start)
    done = progress.get(field) or {}
    if not start.get(field) or done.get("key") or done.get("state") or progress.get("work_item_id"):
        return  # no issue in scope, or it exists, may exist, or the platform item took its place
    session = await _session(db, session_id)
    progress[field] = await ticket_start.required(start).create(
        db, session=session, owner_id=owner_id, ticket=start[field], description=start["work_item"]["description"],
        approval_id=approval_id, user_message_id=_held_message_id(session), progress=progress)
    await _keep(db, session_id, progress)


def _held_message_id(session: AgentSession) -> str:
    from .phased_start import _proposal

    return _text((_proposal(session) or {}).get(HELD_MESSAGE_FIELD))


async def _item_step(db: AsyncSession, session_id: str, user: User, start: dict[str, Any],
                     progress: dict[str, Any]) -> WorkItem:
    from fastapi import HTTPException

    found = await db.get(WorkItem, _text(progress.get("work_item_id"))) if progress.get("work_item_id") else None
    if found is not None:
        return found
    try:
        async with db.begin_nested():  # a savepoint: the caller's objects (the decided approval) stay loaded
            item = await _new_item(db, user, start, progress.get(ticket_field(start)))
    except HTTPException as error:
        raise _StepFailedError(refusal_text(error)) from error
    progress.update(work_item_id=item.id, work_item_key=item.source_key)
    await _keep(db, session_id, progress)  # one commit: the item is never stored without its record
    return await db.get(WorkItem, progress["work_item_id"])


async def _budget_step(db: AsyncSession, user: User, start: dict[str, Any], item: WorkItem) -> None:
    budget = start.get("budget")
    if not isinstance(budget, dict) or not budget:
        return
    from ..secure_work.access import work_item_in_scope, work_scope_project_ids
    from ..workflow_runs.limits import patch_run_limits

    if not work_item_in_scope(await work_scope_project_ids(db, user), item):
        raise _StepFailedError("The budget could not be set: the Work item is outside your Workspaces.")
    try:
        item.run_limits = patch_run_limits(item.run_limits, {"budget": budget}) or None
    except ValueError as error:
        raise _StepFailedError(f"The budget could not be set: {error}") from error
    await db.commit()


async def _run_step(db: AsyncSession, user: User, start: dict[str, Any], item: WorkItem,
                    progress: dict[str, Any]) -> None:
    from fastapi import HTTPException

    from ..workflow_runs import records

    target = await _chosen_target(db, user, start)
    # Never inside a savepoint: the run's first steps commit on their own (a platform action's tool records its
    # connection's health with a commit, ``circuit_breaker``; an external step commits its lease), and a commit
    # closes the savepoint. A refusal removes the run's chat session instead (it never stays without its run), and
    # nothing else is rolled back (a full rollback would expire the decided approval the caller still reads).
    run_session = await records.new_chat_session(db, user, item.project_id)
    try:
        run = await records.start_run(
            db, user=user, workflow_key=start["workflow_key"], project_id=item.project_id, work_item_id=item.id,
            session=run_session, runtime_target=target,
            repository=_text(dict(start.get("repository") or {}).get("ref")) or None)
    except (records.WorkflowRunError, HTTPException) as error:
        await _discard_session(db, run_session)
        state = getattr(error, "state", None)  # a typed run refusal keeps its state and reason
        raise _StepFailedError(refusal_text(error), state=state,
                               reason=getattr(error, "code", None) if state else None) from error
    await db.commit()
    progress.update(run_id=run.id, session_id=run_session.id, href=f"/chat?session_id={run_session.id}")


async def _discard_session(db: AsyncSession, run_session: AgentSession) -> None:
    from sqlalchemy import select

    from ...models import WorkflowRunSession

    bound = (await db.execute(select(WorkflowRunSession.id).where(
        WorkflowRunSession.session_id == run_session.id).limit(1))).first()
    if bound is None:
        await db.delete(run_session)
        await db.flush()


class _StepFailedError(Exception):
    def __init__(self, message: str, *, state: str | None = None, reason: str | None = None) -> None:
        super().__init__(message)
        self.state = state
        self.reason = reason


def _record_start(session: AgentSession, proposal_id: str, run_id: str) -> None:
    metadata = dict(session.metadata_ or {})
    starts = {**dict(metadata.get(STARTS_METADATA_KEY) or {}), proposal_id: run_id}
    metadata[STARTS_METADATA_KEY] = dict(list(starts.items())[-MAX_RECORDED_STARTS:])
    session.metadata_ = metadata


def started_run_of(metadata: Any, proposal_id: str) -> str | None:
    starts = metadata.get(STARTS_METADATA_KEY) if isinstance(metadata, dict) else None
    run_id = starts.get(proposal_id) if isinstance(starts, dict) else None
    return run_id if isinstance(run_id, str) and run_id else None


async def _run_start(db: AsyncSession, *, session_id: str, owner_id: str, proposal_id: str, start: dict[str, Any],
                     approval_id: str | None, previous: dict[str, Any]) -> None:
    progress = {key: value for key, value in previous.items() if key not in REFUSAL_KEYS}
    try:
        await _steps(db, session_id=session_id, owner_id=owner_id, start=start, approval_id=approval_id,
                     progress=progress)
        progress.pop(ATTEMPT, None)
        session = await _keep(db, session_id, progress)
    except (asyncio.CancelledError, Exception):  # Boundary: the record says what a retry may repeat
        await finish_write(_keep_interrupted(db, session_id, progress))
        raise
    if "run_id" in progress:
        _record_start(session, proposal_id, progress["run_id"])
    logger.info("workflow_start.answered", extra={"session_id": session_id, "proposal_id": proposal_id,
                                                  "outcome": "error" if "error" in progress else "started"})
    await post_answer(db, session, started_message(start, progress),
                **({"completion_reason": progress["reason"]} if progress.get("state") else {}))


async def _keep_interrupted(db: AsyncSession, session_id: str, progress: dict[str, Any]) -> None:
    try:
        await db.rollback()
        await _keep(db, session_id, interrupted(progress))
    except Exception:  # Boundary: the interruption itself must reach the caller, whatever the bookkeeping does
        logger.exception("workflow_start.interruption_not_recorded", extra={"session_id": session_id})


async def _steps(db: AsyncSession, *, session_id: str, owner_id: str, start: dict[str, Any], approval_id: str | None,
                 progress: dict[str, Any]) -> None:
    from .phased_start_repository import missing_text

    user = await db.get(User, owner_id)
    try:
        if not _text(start.get("project_id")):  # a run needs a Workspace: nothing is created
            from ..run_admission.denials import MESSAGES, STATE_NEEDS_CONFIGURATION, WORKSPACE_REQUIRED

            raise _StepFailedError(MESSAGES[WORKSPACE_REQUIRED], state=STATE_NEEDS_CONFIGURATION,
                                   reason=WORKSPACE_REQUIRED)
        missing = missing_text(start.get("repository"))
        if missing:  # a run without its repository would stop at its first step: nothing is created
            raise _StepFailedError(missing)
        await _ticket_step(db, session_id, owner_id, start, progress, approval_id)
        item = await _item_step(db, session_id, user, start, progress)
        await _budget_step(db, user, start, item)
        progress[ATTEMPT] = new_attempt(STEP_RUN)
        await _keep(db, session_id, progress)
        await _run_step(db, user, start, item, progress)
    except _StepFailedError as failed:
        # A typed refusal says what to configure; any other refusal is tried again by the next Start.
        progress["error"] = str(failed) if failed.state else _retry_hint(str(failed))
        if failed.state:
            progress.update(state=failed.state, reason=failed.reason)


async def answer_phased_start(db: AsyncSession, *, session: AgentSession, owner_id: str, proposal_id: str,
                              approved: bool, message: str = "", approval_id: str | None = None,
                              user_message_id: str = "") -> bool:
    from .proposal_decision import DECISIONS_METADATA_KEY, MAX_RECORDED_DECISIONS, pending_workflow_proposal

    pending = pending_workflow_proposal(session.metadata_)
    if pending is None or not pending.get("phased") or pending.get("proposal_id") != proposal_id:
        return False
    metadata = dict(session.metadata_ or {})
    decisions = dict(metadata.get(DECISIONS_METADATA_KEY) or {})
    if proposal_id in decisions:
        return True  # answered once: a repeated resume starts nothing
    decisions[proposal_id] = DECISION_APPLY if approved else DECISION_SKIP
    metadata[DECISIONS_METADATA_KEY] = dict(list(decisions.items())[-MAX_RECORDED_DECISIONS:])
    session.metadata_ = metadata
    if not approved:
        await post_answer(db, session, None)  # Deny: nothing starts, nothing is sent again
        return True
    start = pending.get("start") if isinstance(pending.get("start"), dict) else await build_start_draft(
        db, session=session, workflow_key=_text(pending.get("workflow_key")), message=message)
    started = {ATTEMPT: new_attempt()}
    update_proposal(session, start=start, started=started, **{HELD_MESSAGE_FIELD: user_message_id})
    await db.commit()  # the answer is recorded before anything starts: a repeated resume finds it
    await _run_start(db, session_id=session.id, owner_id=owner_id, proposal_id=proposal_id, start=start,
                     approval_id=approval_id, previous=started)
    return True


async def retry_phased_start(db: AsyncSession, *, session: AgentSession, owner_id: str, proposal_id: str) -> bool:
    pending = await claim_retry(db, session_id=session.id, proposal_id=proposal_id)
    if pending is None:
        return False
    await _run_start(db, session_id=session.id, owner_id=owner_id, proposal_id=proposal_id, start=pending["start"],
                     approval_id=None, previous=pending["started"])
    return True


__all__ = ["STARTS_METADATA_KEY", "answer_phased_start", "retry_phased_start", "started_run_of"]
