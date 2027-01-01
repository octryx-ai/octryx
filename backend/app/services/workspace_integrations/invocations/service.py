"""Invocations: start a workflow, an Action or an agent turn with input, and read its explicit state."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, time
from decimal import Decimal
from typing import Any

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from ....models import DeviceJob, User, WorkspaceIntegration
from ....models.integration import Invocation
from ....time_utils import ensure_utc, utc_now
from ...access_control import get_project_role_for_user, workspace_not_found
from ...api_key.key_scopes import key_grants
from ...session_contracts.turn_end import CompletedTurnHandler
from .callback_target import checked_callback_url
from .inputs import InputError, bounded_input, content_refusal
from .starts import STARTERS
from .states import DENIED, QUEUED, TARGET_KINDS, TERMINAL, observed_state

TARGET_SCOPES = {"workflow": "workflow:execute", "action": "tasks:trigger", "agent": "sessions:write"}
# Following an invocation reads its target's answer: a key holds that target's read scope, or the scope to start it.
READ_SCOPES = {"workflow": "workflow:read", "action": "tasks:read", "agent": "sessions:read"}
NOT_FOUND = {"code": "invocation_not_found", "message": "Unknown invocation."}
REFUSED_INPUT_DIGEST = "input_sha256"


def _refusal(status: int, code: str, message: str, **extra: Any) -> HTTPException:
    return HTTPException(status_code=status, detail={"state": "denied", "code": code, "message": message, **extra})


def invocation_view(invocation: Invocation) -> dict[str, Any]:
    return {
        "id": invocation.id,
        "workspace_id": invocation.project_id,
        "target": {"kind": invocation.target_kind, "key": invocation.target_key},
        "status": invocation.status,
        "reason": invocation.reason,
        "result": invocation.result,
        "idempotency_key": invocation.idempotency_key,
        "created_at": ensure_utc(invocation.created_at).isoformat() if invocation.created_at else None,
        "finished_at": ensure_utc(invocation.finished_at).isoformat() if invocation.finished_at else None,
        "status_url": f"/api/v1/invocations/{invocation.id}",
        "events_url": f"/api/v1/invocations/{invocation.id}/events/stream",
    }


async def _integration_of(db: AsyncSession, user: User) -> WorkspaceIntegration | None:
    return (await db.execute(select(WorkspaceIntegration).where(
        WorkspaceIntegration.principal_user_id == user.id,
        WorkspaceIntegration.deleted_at.is_(None)))).scalar_one_or_none()


async def _spent_today(db: AsyncSession, user_id: str) -> Decimal:
    since = datetime.combine(utc_now().date(), time.min)
    total = (await db.execute(select(func.coalesce(func.sum(DeviceJob.cost_usd), 0)).where(
        DeviceJob.owner_user_id == user_id, DeviceJob.created_at >= since))).scalar_one()
    return Decimal(str(total or 0))


async def _existing(db: AsyncSession, user_id: str, key: str | None) -> Invocation | None:
    if not key:
        return None
    return (await db.execute(select(Invocation).where(Invocation.requested_by_user_id == user_id,
                                                      Invocation.idempotency_key == key))).scalar_one_or_none()


def _digest(value: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, default=str).encode("utf-8")).hexdigest()


def _same_request(invocation: Invocation, workspace_id: str, kind: str, key: str, value: dict[str, Any]) -> bool:
    # Refused input is never stored, only its digest: a retry of the same refused request is still the same request.
    stored = dict(invocation.reason or {}).get(REFUSED_INPUT_DIGEST) or _digest(dict(invocation.input or {}))
    return (invocation.project_id, invocation.target_kind, invocation.target_key, stored) == (
        workspace_id, kind, key, _digest(value))


def _reused(existing: Invocation, workspace_id: str, kind: str, key: str, value: dict[str, Any]) -> Invocation:
    if not _same_request(existing, workspace_id, kind, key, value):
        raise _refusal(409, "idempotency_conflict", "The idempotency key was used for another request.")
    return existing


async def _cost_refusal(db: AsyncSession, user: User) -> dict[str, Any] | None:
    integration = await _integration_of(db, user)
    cap = integration.daily_cost_cap_usd if integration is not None else None
    if cap is not None and await _spent_today(db, user.id) >= Decimal(str(cap)):
        return {"code": "daily_cost_cap_reached", "message": "The integration reached its daily cost cap."}
    return None


async def create_invocation(db: AsyncSession, user: User, workspace_id: str, *, kind: str, key: str,
                            raw_input: Any, idempotency_key: str | None, callback_url: str | None,
                            key_scopes: list[str] | None, api_key_id: str | None,
                            on_turn_completed: CompletedTurnHandler,
                            thread_id: str | None = None) -> tuple[Invocation, bool]:
    if await get_project_role_for_user(db, user.id, workspace_id) is None:
        raise workspace_not_found()
    if kind not in TARGET_KINDS:
        raise _refusal(422, "unknown_target_kind", "The target kind is workflow, action or agent.")
    if key_scopes is not None and not key_grants(key_scopes, TARGET_SCOPES[kind]):
        raise _refusal(403, "scope_missing", f"The API key lacks the scope {TARGET_SCOPES[kind]}.",
                       required_scope=TARGET_SCOPES[kind])
    try:
        value = bounded_input(raw_input)
    except InputError as error:
        raise HTTPException(status_code=422, detail=error.detail()) from None
    user_id = user.id  # read before a rollback could expire it
    if (existing := await _existing(db, user_id, idempotency_key)) is not None:
        return _reused(existing, workspace_id, kind, key, value), False
    integration = await _integration_of(db, user)
    callback = await checked_callback_url(integration, callback_url)
    refused = await content_refusal(db, workspace_id, value)
    if refused is not None:
        refused = {**refused, REFUSED_INPUT_DIGEST: _digest(value)}
    invocation = Invocation(project_id=workspace_id, requested_by_user_id=user_id, target_kind=kind, target_key=key,
                            integration_id=integration.id if integration is not None else None,
                            api_key_id=api_key_id, input={} if refused else value,
                            idempotency_key=idempotency_key or None, status=QUEUED, callback_url=callback,
                            session_id=thread_id or None)
    db.add(invocation)
    try:
        await db.flush()
    except IntegrityError:
        await db.rollback()
        if (existing := await _existing(db, user_id, idempotency_key)) is not None:
            return _reused(existing, workspace_id, kind, key, value), False
        raise
    refused = refused or await _cost_refusal(db, user)
    if refused is not None:
        _settle(invocation, DENIED, refused, None)
    else:
        try:
            ports = {"on_turn_completed": on_turn_completed} if kind == "agent" else {}
            started = await STARTERS[kind](db, user, invocation, **ports)
        except InputError as error:
            started = None
            _settle(invocation, DENIED, error.detail(), None)
        if started is not None:
            for name, linked in started.links.items():
                setattr(invocation, name, linked)
            _settle(invocation, started.status, started.reason, None)
    await db.commit()
    await db.refresh(invocation)
    return invocation, True


def _settle(invocation: Invocation, status: str, reason: dict | None, result: dict | None) -> bool:
    changed = (invocation.status, invocation.reason, invocation.result) != (status, reason, result)
    invocation.status, invocation.reason, invocation.result = status, reason, result
    if status in TERMINAL and invocation.finished_at is None:
        invocation.finished_at = utc_now()
        if invocation.callback_url and invocation.callback_state is None:
            invocation.callback_state, invocation.callback_next_at = "pending", utc_now()
    return changed


async def refresh(db: AsyncSession, invocation: Invocation) -> bool:
    status, reason, result = await observed_state(db, invocation)
    return _settle(invocation, status, reason, result)


async def readable_invocation(db: AsyncSession, user: User, invocation_id: str, *,
                              key_scopes: list[str] | None = None) -> Invocation:
    invocation = await db.get(Invocation, invocation_id)
    if invocation is None:
        raise HTTPException(status_code=404, detail=NOT_FOUND)
    if invocation.requested_by_user_id != user.id and await get_project_role_for_user(
            db, user.id, invocation.project_id) not in ("admin", "owner"):
        raise HTTPException(status_code=404, detail=NOT_FOUND)
    kind = invocation.target_kind
    if key_scopes is not None and not (key_grants(key_scopes, READ_SCOPES.get(kind, "admin"))
                                       or key_grants(key_scopes, TARGET_SCOPES.get(kind, "admin"))):
        raise _refusal(403, "scope_missing", f"The API key lacks the scope {READ_SCOPES.get(kind)}.",
                       required_scope=READ_SCOPES.get(kind))
    if await refresh(db, invocation):
        await db.commit()
        await db.refresh(invocation)
    return invocation


__all__ = ["READ_SCOPES", "TARGET_SCOPES", "create_invocation", "invocation_view", "readable_invocation", "refresh"]
