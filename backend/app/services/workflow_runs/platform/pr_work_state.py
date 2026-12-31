"""A run's opened pull request moves its Work item to Review on the board."""

from __future__ import annotations

import logging
from types import SimpleNamespace
from typing import Any

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ....models import User, WorkflowRun, WorkItemStateEvent
from ....models.runtime.secure_work import WorkItem
from ....models.runtime.work_persistence_compat import PREVIEW_KEY, stored_preview
from ....time_utils import utc_now
from ...secure_work.activation import CODE_ADAPTER_MISSING, CODE_WRITE_DISABLED, WorkActivationError
from ...secure_work.external_actions import run_tracker_action
from ...secure_work.intake.registry import source_for
from ...secure_work.platform_items import PLATFORM_SOURCE_TYPE, is_platform_work_item
from ...secure_work.sync_policy import DEFAULT_MOVE, require_write_back
from ..execution_authority import ACCESS_REVOKED, requester_may_act
from ..records import record_event
from ..write_compat import stored_reply, tracker_reply

logger = logging.getLogger(__name__)

EVENT_KIND = "work_state"
STATE_DEVELOPMENT, STATE_REVIEW = "development", "review"
NO_WORKFLOW = "no_workflow_in_scope"
#: Stored in actions and events, and part of an action's fingerprint: a changed value orphans confirmed receipts.
_TERMINAL = frozenset({"done", "completed", "cancelled", "canceled", "rejected", "superseded"})


def _skipped(to_state: str, reason: str) -> dict[str, Any]:
    return {"status": "skipped", "reason": reason, "to_state": to_state}


async def _refused_write(_db: AsyncSession, **_: Any) -> dict[str, Any]:
    # Reached only if the intake was switched on after the host refused: this move still sends nothing.
    return {"status": CODE_WRITE_DISABLED}


async def _move_board_only(db: AsyncSession, item: WorkItem, user: User, to_state: str, reason: str) -> dict[str, Any]:
    if to_state not in (STATE_DEVELOPMENT, STATE_REVIEW):
        return _skipped(to_state, NO_WORKFLOW)
    previous = str(item.work_state or "").strip() or "intake"
    # The action ledger still decides: an unsettled write or an emergency stop keeps the item where it is.
    written = await run_tracker_action(
        db, driver=_refused_write, item=item, workflow=SimpleNamespace(id=DEFAULT_MOVE),
        preview={"from_state": item.work_state, "to_state": to_state, "applied_by": {"user_id": user.id},
                 PREVIEW_KEY: {"effects_hash": DEFAULT_MOVE}})
    execution = {key: written[key] for key in ("status", "transition_name", "resulting_status") if key in written}
    executed = bool(written.get("executed"))  # A write confirmed earlier whose local move was rolled back
    if executed:
        execution["status"] = "executed"
        item.source_status = str(written.get("resulting_status") or "")[:120] or item.source_status
    item.work_state, item.updated_at = to_state, utc_now()
    db.add(WorkItemStateEvent(
        work_item_id=item.id, from_state=previous, to_state=to_state, actor_id=user.id, reason=reason,
        source="platform_lifecycle", dry_run=False, conflict_json={},
        source_sync_preview_json=stored_preview(DEFAULT_MOVE, writes=executed, execution=execution)))
    return {"status": "applied", "from_state": previous, "to_state": to_state, "mode": DEFAULT_MOVE,
            **stored_reply(execution)}


async def _move_without_workflow(db: AsyncSession, item: WorkItem, user: User, to_state: str,
                                 skipped: dict[str, Any], reason: str) -> dict[str, Any]:
    source = source_for(item.source_type)
    if source is None:
        return _skipped(to_state, CODE_ADAPTER_MISSING)
    move = getattr(source, "move_by_status_category", None)
    if not callable(move):
        return skipped
    if str(item.work_state or "").strip() in _TERMINAL:
        return _skipped(to_state, "terminal_state")
    try:
        try:
            await require_write_back(db, item.id, DEFAULT_MOVE)
        except WorkActivationError:
            return await _move_board_only(db, item, user, to_state, reason)
        return await move(db, item, current_user=user, to_state=to_state, reason=reason)
    except HTTPException as refused:  # A refused or unknown write keeps the item's state and never breaks the run
        detail = refused.detail if isinstance(refused.detail, dict) else {}
        code = str(detail.get("code") or "tracker_refused")
        logger.warning("work_item_auto_transition_skipped source_key=%s reason=%s", item.source_key, code)
        return _skipped(to_state, code)


async def _move(db: AsyncSession, run: WorkflowRun, item: WorkItem, user: User, to_state: str,
                reason: str) -> dict[str, Any]:
    from ...secure_work.lifecycle_transitions import auto_transition_work_item  # noqa: PLC0415

    if not is_platform_work_item(item) and not await requester_may_act(db, run):
        return _skipped(to_state, ACCESS_REVOKED)
    result = await auto_transition_work_item(db, item=item, current_user=user, to_state=to_state, reason=reason)
    if result.get("reason") == NO_WORKFLOW and str(item.source_type or "") != PLATFORM_SOURCE_TYPE:
        result = await _move_without_workflow(db, item, user, to_state, result, reason)
    return result


async def move_item(db: AsyncSession, run: WorkflowRun, item: WorkItem, user: User, to_state: str,
                    reason: str) -> dict:
    result = await _move(db, run, item, user, to_state, reason)
    reply = tracker_reply(result)
    record_event(db, run, EVENT_KIND, detail={"kind": "work_state", "item": item.source_key, "to_state": to_state,
                                              "result": result.get("status"), "reason": result.get("reason"),
                                              **({"mode": result.get("mode"), **stored_reply(reply)} if reply else {})})
    return result


async def _epic_of(db: AsyncSession, item: WorkItem) -> WorkItem | None:
    if not item.epic_key:
        return None
    rows = (await db.execute(select(WorkItem).where(
        WorkItem.source_key == item.epic_key, WorkItem.source_type == item.source_type,
        WorkItem.project_id == item.project_id if item.project_id else WorkItem.project_id.is_(None),
    ))).scalars().all()
    return rows[0] if len(rows) == 1 else None


async def epic_in_progress(db: AsyncSession, run: WorkflowRun, story: WorkItem, user: User | None) -> None:
    epic = await _epic_of(db, story) if user is not None else None
    if epic is not None and str(epic.work_state or "") in ("", "intake", "clarification", "ready_for_plan", "planning",
                                                          "plan_review", "ready_for_development"):
        await move_item(db, run, epic, user, STATE_DEVELOPMENT,
                        f"Workflow run '{run.title}' builds its story {story.source_key}.")


async def pull_request_opened(db: AsyncSession, run: WorkflowRun, item: WorkItem, user: User | None) -> None:
    if user is None or str(item.issue_type or "").strip().lower() == "epic":
        return
    await move_item(db, run, item, user, STATE_REVIEW, f"Workflow run '{run.title}' opened its pull request.")
    await epic_in_progress(db, run, item, user)
