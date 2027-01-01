"""A Jira Work item moves along a workflow run's lifecycle by Jira's status category when no write-back is defined."""

from __future__ import annotations

import logging
from types import SimpleNamespace
from typing import Any

import httpx
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.outbound_egress import CONNECTION_JIRA, egress_transport

from ....models import User, WorkItem, WorkItemStateEvent
from ....time_utils import utc_now
from ..action_transport import release_before_io, send_effect
from ..activation import WorkActivationError
from ..external_actions import run_tracker_action
from ..sync_policy import DEFAULT_MOVE as MODE
from ..sync_policy import require_write_back
from .jira_scope import writable_issue
from .jira_state_sync import _jira_access
from .transition_resolution import _target_category

logger = logging.getLogger(__name__)

SOURCE = "platform_lifecycle"
CATEGORY = "indeterminate"
#: Work state -> name hints of the Jira target status, in order of preference (all in ``indeterminate``).
TARGETS: dict[str, tuple[str, ...]] = {"development": ("progress", "develop"), "review": ("review", "progress")}
_TERMINAL = frozenset({"done", "completed", "cancelled", "canceled", "rejected", "superseded"})


def pick_transition(available: list[dict[str, Any]], to_state: str, current_status: str = "") -> dict[str, Any] | None:
    current = current_status.strip().lower()
    candidates = [entry for entry in available if _target_category(entry) == CATEGORY
                  and str((entry.get("to") or {}).get("name") or "").strip().lower() != current]
    for hint in TARGETS.get(to_state, ()):
        named = [entry for entry in candidates if hint in str((entry.get("to") or {}).get("name") or "").lower()]
        if named:
            return named[0]
    return candidates[0] if len(candidates) == 1 else None


def _not_applied(db: AsyncSession, detail: str) -> dict[str, Any]:
    # Jira certainly changed nothing: the action closes as not sent instead of waiting for an operator.
    db.info.pop("work_write_started", None)
    return {"status": "failed", "detail": detail}


async def _write_to_jira(db: AsyncSession, *, item: WorkItem, preview: dict[str, Any], **_: Any) -> dict[str, Any]:
    base_url, authorization, _cloud, allowed, http_auth = await _jira_access(item, db)
    try:
        writable_issue(item.source_key, allowed)
    except HTTPException:
        return {"status": "scope_not_allowed"}
    if not base_url or not (authorization or http_auth):
        return {"status": "not_configured"}
    headers = {**authorization, "Accept": "application/json", "Content-Type": "application/json"}
    url = f"{base_url}/rest/api/2/issue/{item.source_key}/transitions"
    # The lookup is a request too: the intake can be switched off after the action was reserved.
    await require_write_back(db, item.id, MODE)
    await release_before_io(db)
    # A followed redirect could repeat the write or turn it into a read whose answer looks like success.
    async with httpx.AsyncClient(timeout=30, follow_redirects=False, auth=http_auth,
                                 transport=egress_transport(CONNECTION_JIRA)) as client:
        try:
            listing = await client.get(url, headers=headers)
            if not listing.is_success:
                return {"status": "failed", "detail": f"transitions lookup {listing.status_code}"}
            available = [entry for entry in listing.json().get("transitions") or [] if isinstance(entry, dict)]
        except (httpx.HTTPError, ValueError) as error:
            return {"status": "failed", "detail": type(error).__name__}
        matched = pick_transition(available, preview["to_state"], str(item.source_status or ""))
        if matched is None:
            return {"status": "not_offered", "offered": [
                f"{entry.get('name')} -> {(entry.get('to') or {}).get('name')}" for entry in available]}
        try:
            response = await send_effect(db, "transition", client.post, url, headers=headers,
                                         json={"transition": {"id": str(matched.get("id"))}})
        except (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout) as error:
            return _not_applied(db, type(error).__name__)
    if response.is_client_error:
        return _not_applied(db, f"transition {response.status_code}")
    if not response.is_success:  # A redirect or server failure after the request was taken: it may have been applied
        raise HTTPException(502, detail={"code": "external_action_uncertain"})
    return {"executed": True, "transition_name": matched.get("name"),
            "resulting_status": str((matched.get("to") or {}).get("name") or "").strip()}


async def _run_move(db: AsyncSession, item: WorkItem, *, user_id: str, to_state: str) -> dict[str, Any]:
    preview = {"from_state": item.work_state, "to_state": to_state, "applied_by": {"user_id": user_id},
               "jira_sync_preview": {"effects_hash": MODE}}
    try:
        result = await run_tracker_action(
            db, driver=_write_to_jira, item=item, workflow=SimpleNamespace(id=MODE), preview=preview)
    except WorkActivationError as refused:
        # Switched off under way: the only write was not sent, so the item moves locally as with an inactive intake.
        return {"status": refused.code}
    if not result.get("executed"):
        return result
    if result["resulting_status"]:
        item.source_status = result["resulting_status"][:120]
    return {"status": "executed", "transition_name": result["transition_name"],
            "resulting_status": result["resulting_status"]}


async def move_by_status_category(db: AsyncSession, item: WorkItem, *, current_user: User, to_state: str,
                                  reason: str) -> dict[str, Any]:
    previous = str(item.work_state or "").strip() or "intake"
    if to_state not in TARGETS or str(item.source_type or "") != "jira":
        return {"status": "skipped", "reason": "no_workflow_in_scope", "to_state": to_state}
    if previous in _TERMINAL:
        return {"status": "skipped", "reason": "terminal_state", "to_state": to_state}
    if previous == to_state:
        return {"status": "unchanged", "to_state": to_state}
    try:
        jira = await _run_move(db, item, user_id=current_user.id, to_state=to_state)
    except HTTPException as refused:
        # Stopped or unknown: the item keeps its state, or a repeat after the resume would find nothing to do.
        detail = refused.detail if isinstance(refused.detail, dict) else {}
        reason_code = detail.get("code") or "tracker_refused"
        logger.warning("work_item_auto_transition_skipped source_key=%s reason=%s", item.source_key, reason_code)
        return {"status": "skipped", "reason": reason_code, "to_state": to_state}
    item.work_state = to_state
    item.updated_at = utc_now()
    db.add(WorkItemStateEvent(
        work_item_id=item.id, from_state=previous, to_state=to_state, actor_id=current_user.id, reason=reason,
        source=SOURCE, dry_run=False, conflict_json={},
        jira_sync_preview_json={"mode": MODE, "will_mutate_jira": jira["status"] == "executed", "execution": jira},
    ))
    logger.info("work_item_auto_transition_applied source_key=%s state=%s mode=%s jira=%s", item.source_key,
                to_state, MODE, jira["status"])
    return {"status": "applied", "from_state": previous, "to_state": to_state, "mode": MODE, "jira": jira}


__all__ = ["MODE", "TARGETS", "move_by_status_category", "pick_transition"]
