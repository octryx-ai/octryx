"""Sending an analysis back to ServiceNow as a work note: confirmed, and off by default."""

from __future__ import annotations

import asyncio
import hashlib
import uuid
from typing import Any

import httpx
from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import flag_modified

from ....finish_write import finish_write
from ....models import AuditLog, SafeModeState, User, WorkExternalAction, WorkItem
from ....time_utils import utc_now
from ...ai_marking import MarkingFacts, marker_line, with_marker
from ...ai_marking_responsible import display_name
from ...connector_auth.oidc_client_credentials import OidcTokenError
from ...connector_auth.servicenow import resolve_servicenow_auth
from ...outbound_egress import CONNECTION_SERVICENOW, egress_transport
from ...secret_scan import contains_secret
from ...servicenow_scripted import (
    WORKNOTE_MODES,
    WORKNOTE_OFF,
    WORKNOTE_PATH_FIELD,
    WORKNOTE_TABLE_API,
    worknote_mode,
    worknote_problems,
)
from ..activation import CODE_WRITE_DISABLED, WorkActivationError, require_active_binding
from ..external_actions import COMPLETED, DISPATCHING, NOT_SENT, UNCERTAIN
from ..item_connection import work_item_connection_config
from ..plans.plan_write_lock import work_item_lock_statement
from ..sync_policy import SYNC_MODE_DRY_RUN, intake_sync_mode
from .config import SOURCE_TYPE

CODE_DISABLED = "servicenow_worknote_disabled"
CODE_NOT_CONFIGURED = "servicenow_worknote_not_configured"
CODE_NOT_SERVICENOW = "servicenow_worknote_not_a_servicenow_item"
CODE_NO_ANALYSIS = "servicenow_worknote_no_analysis_note"
CODE_ALREADY_POSTED = "servicenow_worknote_already_posted"
CODE_SECRET = "servicenow_worknote_secret_detected"
CODE_FAILED = "servicenow_worknote_failed"
POST_AUDIT_ACTION = "secure_work.servicenow_worknote.posted"
DISABLED_HINT = "Work notes to ServiceNow are off; an admin enables servicenow_worknote_mode on the connector."
MAX_WORKNOTE_CHARS = 4000
REQUEST_TIMEOUT = 408


def _refuse(status: int, state: str, code: str, message: str) -> HTTPException:
    return HTTPException(status_code=status, detail={"state": state, "code": code, "message": message})


def _analysis_note(item: WorkItem, note_at: str | None) -> tuple[int, dict[str, Any]] | None:
    notes = (item.source_fields_json or {}).get("platform_notes") or []
    candidates = [(index, note) for index, note in enumerate(notes)
                  if isinstance(note, dict) and note.get("kind") == "analysis"
                  and (note_at is None or note.get("at") == note_at)]
    return candidates[-1] if candidates else None


def worknote_text(note: dict[str, Any]) -> str:
    summary = note.get("summary")
    if not isinstance(summary, str) or not summary.strip():
        summary = str(note.get("note") or "").strip().split("\n\n", 1)[0]
    return summary.strip()[:MAX_WORKNOTE_CHARS]


async def _require_intake(db: AsyncSession, item: WorkItem) -> None:
    # The connector's work-note mode allows the write; the intake must be active and not set to preview only.
    if intake_sync_mode(await require_active_binding(db, item.id)) == SYNC_MODE_DRY_RUN:
        raise WorkActivationError(CODE_WRITE_DISABLED)


async def send_worknote(
    db: AsyncSession, *, item: WorkItem, user: User, note_at: str | None, confirm: bool
) -> dict[str, Any]:
    if item.source_type != SOURCE_TYPE:
        raise _refuse(409, "denied", CODE_NOT_SERVICENOW, "Only a ServiceNow work item has a ServiceNow work note.")
    await _require_intake(db, item)
    config, refused = await work_item_connection_config(db, item, SOURCE_TYPE)
    if refused:
        raise _refuse(409, "needs_configuration", refused, "No connection of this Workspace serves the record's table.")
    mode = worknote_mode(config)
    if mode == WORKNOTE_OFF:
        raise _refuse(409, "disabled", CODE_DISABLED, DISABLED_HINT)
    if mode not in WORKNOTE_MODES or worknote_problems(config):
        raise _refuse(409, "needs_configuration", CODE_NOT_CONFIGURED, "The work-note settings are incomplete.")
    found = _analysis_note(item, note_at)
    if found is None:
        raise _refuse(404, "not_found", CODE_NO_ANALYSIS, "The work item has no such analysis note.")
    note = found[1]
    if note.get("worknote_posted_at"):
        raise _refuse(409, "denied", CODE_ALREADY_POSTED, "This analysis was already sent as a work note.")
    text = worknote_text(note)
    if not text:
        raise _refuse(404, "not_found", CODE_NO_ANALYSIS, "The analysis note has no summary.")
    if contains_secret(text):
        raise _refuse(422, "denied", CODE_SECRET, "The summary contains secret material; it is never sent.")
    # The person who confirms the send answers for it; the preview shows the line that goes out.
    if display_name(user):
        facts = MarkingFacts(responsible=display_name(user))
        room = MAX_WORKNOTE_CHARS - len(marker_line(facts)) - 2
        text = with_marker(text[:room].rstrip(), facts)
    fields = dict((item.source_fields_json or {}).get("servicenow") or {})
    target = {"mode": mode, "table": fields.get("table") or item.issue_type, "number": item.source_key}
    if not confirm:
        return {"state": "needs_confirmation", "preview": {**target, "text": text}}
    index, action = await _claim(db, item, note, user)
    try:
        await _post(config, mode, target, str(fields.get("sys_id") or item.source_id or ""), text)
    except HTTPException:
        action.state, action.active_item_id = NOT_SENT, None
        action.receipt = {**action.receipt, "steps": {"worknote": "rejected"}}
        await finish_write(_release(db, item, index, action.id))
        raise
    except (httpx.HTTPError, TimeoutError):
        action.state = UNCERTAIN
        await finish_write(db.commit())
        raise HTTPException(409, detail={"code": "external_action_uncertain", "action_id": action.id}) from None
    except (asyncio.CancelledError, Exception):  # Boundary: an interrupted send must not stay "in progress".
        action.state = UNCERTAIN
        await finish_write(db.commit())
        raise
    action.state, action.active_item_id = COMPLETED, None
    action.receipt = {**action.receipt, "steps": {"worknote": "accepted"}}
    db.add(AuditLog(user_id=user.id, action=POST_AUDIT_ACTION, resource_type="work_item", resource_id=item.id,
                    project_id=item.project_id,
                    details={"mode": mode, "table": target["table"], "chars": len(text)}))
    # ServiceNow has answered: neither a cancellation nor the caller's rollback may lose that evidence.
    await finish_write(db.commit())
    return {"state": "posted", **target}


async def _set_note(db: AsyncSession, item: WorkItem, index: int, note: dict[str, Any]) -> None:
    notes = list(item.source_fields_json["platform_notes"])
    notes[index] = note
    item.source_fields_json = {**item.source_fields_json, "platform_notes": notes}
    flag_modified(item, "source_fields_json")
    await db.commit()


async def _claim(db: AsyncSession, item: WorkItem, note: dict[str, Any], user: User) -> tuple[int, WorkExternalAction]:
    # Under the row lock: refuse a sent note, else mark it sent and commit.
    # A concurrent confirmation waits here and then sees the marker (SQLite ignores FOR UPDATE)
    locked = (await db.execute(work_item_lock_statement(item.id))).scalar_one()
    current = _analysis_note(locked, note.get("at"))
    if current is None or current[1].get("worknote_posted_at"):
        await db.rollback()
        raise _refuse(409, "denied", CODE_ALREADY_POSTED, "This analysis was already sent as a work note.")
    if await db.scalar(SafeModeState.blocking_query(item.project_id)):
        raise HTTPException(409, detail={"code": "emergency_stop"})
    await _require_intake(db, item)
    index, stored = current
    action = WorkExternalAction(
        id=str(uuid.uuid4()), work_item_id=item.id, active_item_id=item.id, actor_id=user.id,
        fingerprint=hashlib.sha256(f"{item.id}/{stored.get('at')}".encode()).hexdigest(),
        target=SOURCE_TYPE, state=DISPATCHING,
        receipt={"kind": "worknote", "from_state": item.work_state, "to_state": item.work_state,
                 "steps": {"worknote": "sending"}},
    )
    db.add(action)
    try:
        await db.flush()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(409, detail={"code": "external_action_in_progress"}) from None
    await _set_note(db, locked, index, {**stored, "worknote_posted_at": utc_now().isoformat(),
                                        "worknote_posted_by": user.username, "worknote_action_id": action.id})
    return index, action


async def _release(db: AsyncSession, item: WorkItem, index: int, action_id: str) -> None:
    # Under the same row lock as the claim.
    locked = (await db.execute(work_item_lock_statement(item.id))).scalar_one()
    note = dict(locked.source_fields_json["platform_notes"][index])
    if note.pop("worknote_action_id", None) != action_id:
        raise HTTPException(409, detail={"code": "stale_work_item"})
    note.pop("worknote_posted_at", None)
    note.pop("worknote_posted_by", None)
    await _set_note(db, locked, index, note)


async def _post(config: dict[str, Any], mode: str, target: dict[str, Any], sys_id: str, text: str) -> None:
    base_url = str(config.get("servicenow_url") or "").strip().rstrip("/")
    credential = resolve_servicenow_auth(config)
    if not base_url or credential is None or not sys_id.isalnum():
        raise _refuse(409, "needs_configuration", CODE_NOT_CONFIGURED, "The ServiceNow connection is incomplete.")
    headers = {"Accept": "application/json", **credential.headers()}
    try:
        async with httpx.AsyncClient(
            timeout=30, follow_redirects=False, transport=egress_transport(CONNECTION_SERVICENOW),
            auth=credential.http_auth(),
        ) as client:
            if mode == WORKNOTE_TABLE_API:
                response = await client.patch(f"{base_url}/api/now/table/{target['table']}/{sys_id}",
                                              json={"work_notes": text}, headers=headers)
            else:
                body = {"table": target["table"], "sys_id": sys_id, "number": target["number"], "work_notes": text}
                response = await client.post(f"{base_url}{config[WORKNOTE_PATH_FIELD]}", json=body, headers=headers)
    except (OidcTokenError, httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout):
        raise _refuse(502, "failed", CODE_FAILED, "ServiceNow could not be reached.") from None
    if 400 <= response.status_code < 500 and response.status_code != REQUEST_TIMEOUT:
        raise _refuse(502, "failed", CODE_FAILED, f"ServiceNow answered HTTP {response.status_code}.")
    # Any other failure can follow a stored note, even a 500 or a redirect: it stays uncertain until checked.
    response.raise_for_status()


__all__ = ["CODE_DISABLED", "send_worknote", "worknote_text"]
