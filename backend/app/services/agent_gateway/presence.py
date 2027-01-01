"""Presence of governed coding-client sessions: registration, liveness, allowance. ``agent_presence`` lists them."""

from __future__ import annotations

import logging
import re
import uuid
from collections.abc import Mapping
from datetime import timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import AgentPresence, AuditLog, Session
from ...time_utils import utc_now
from ..agent_presence.entries import STATE_ACTIVE, STATE_STOPPED
from ..work_claims.agent_session import STATE_LIMIT_REACHED, session_key_hash
from ..work_claims.handoff_offers import request_handoffs_for_presence
from ..work_claims.session_claims import renew_gateway_claims
from .allowance import Allowance
from .identity import GatewayIdentity
from .presence_devices import device_key_for, registered_device_id
from .seat_credential import PROFILE_SEAT, PROFILES, credential_lifetime, mint_credential
from .session_lapse import resume

logger = logging.getLogger(__name__)

TOUCH_EVERY = timedelta(seconds=15)
REGISTER_AUDIT_ACTION = "agent_gateway.session.registered"

REASON_PROFILE_INVALID = "profile_invalid"
REASON_REGISTRATION_INVALID = "registration_invalid"
REASON_ALREADY_REGISTERED = "session_already_registered"

_NARROW = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/@+-]{0,199}$")
_LIMITS = {"branch": 200, "client": 40, "client_version": 40}


def _optional_field(body: Mapping[str, Any], name: str) -> str | None | bool:
    value = body.get(name)
    if value is None or value == "":
        return None
    if type(value) is not str or len(value) > _LIMITS[name] or not _NARROW.match(value):
        return False
    return value


async def _find(db: AsyncSession, session_key: str) -> AgentPresence | None:
    statement = select(AgentPresence).where(AgentPresence.session_key == session_key)
    return (await db.execute(statement)).scalar_one_or_none()


async def register_session(
    db: AsyncSession, *, identity: GatewayIdentity, session: Session, body: Mapping[str, Any]
) -> dict[str, Any] | str:
    profile = body.get("profile")
    if profile not in PROFILES:
        return REASON_PROFILE_INVALID
    fields = {name: _optional_field(body, name) for name in _LIMITS}
    if any(value is False for value in fields.values()):
        return REASON_REGISTRATION_INVALID
    if await _find(db, identity.session_key) is not None:
        return REASON_ALREADY_REGISTERED
    now = utc_now()
    row = AgentPresence(
        id=str(uuid.uuid4()),
        session_key=identity.session_key,
        session_id=session.id,
        user_id=identity.user.id,
        project_id=identity.workspace_id,
        profile=profile,
        client=fields["client"] or "octryx-claude",
        client_version=fields["client_version"],
        device_key=await device_key_for(db, identity),
        device_id=await registered_device_id(db, identity),
        work_item_key=identity.work_item_key or None,
        branch=fields["branch"],
        state=STATE_ACTIVE,
        registered_at=now,
        last_seen_at=now,
    )
    answer: dict[str, Any] = {"state": "registered", "profile": profile}
    if profile == PROFILE_SEAT:
        credential, hashed = mint_credential()
        row.seat_credential_hash = hashed
        row.seat_credential_expires_at = now + credential_lifetime()
        row.seat_grant_id = identity.grant_id
        row.seat_oauth_client_id = identity.oauth_client_id[:64] or None
        answer.update(
            {"seat_credential": credential, "credential_expires_at": row.seat_credential_expires_at.isoformat() + "Z"}
        )
    db.add(row)
    metadata = dict(session.metadata_ or {})
    metadata["gateway_profile"] = profile
    session.metadata_ = metadata
    db.add(
        AuditLog(
            user_id=identity.user.id,
            action=REGISTER_AUDIT_ACTION,
            resource_type="agent_presence",
            resource_id=row.id,
            project_id=row.project_id,
            details={"profile": profile, "client": row.client, "client_version": row.client_version,
                     "workspace_id": identity.workspace_id},
        )
    )
    await db.flush()
    return answer


async def touch_presence(db: AsyncSession, session_key: str, *, model: str | None = None) -> None:
    row = await _find(db, session_key)
    if row is None or not await resume(db, row):
        return
    now = utc_now()
    changed_model = bool(model) and row.model != model[:100]
    if changed_model:
        row.model = model[:100]
    if changed_model or row.last_seen_at is None or now - row.last_seen_at >= TOUCH_EVERY:
        row.last_seen_at = now
        await renew_gateway_claims(db, session_key_hash(session_key), now)
        await db.flush()


async def record_allowance(db: AsyncSession, session_key: str, allowance: Allowance,
                           engine: str = "claude_code") -> None:
    if not allowance.observed:
        return
    row = await _find(db, session_key)
    if row is None or row.stopped_at is not None:
        return
    for name in ("five_hour_pct", "five_hour_resets_at", "seven_day_pct", "seven_day_resets_at"):
        value = getattr(allowance, name)
        if value is not None:
            setattr(row, name, value)
    if allowance.status is not None:
        row.allowance_status = allowance.status
    stored = Allowance(row.five_hour_pct, row.five_hour_resets_at, row.seven_day_pct, row.seven_day_resets_at,
                       row.allowance_status)
    row.state = STATE_LIMIT_REACHED if stored.limit_reached else STATE_ACTIVE
    row.allowance_updated_at = row.last_seen_at = utc_now()
    from ...metrics.seat_allowance_metrics import observe  # noqa: PLC0415

    observe(engine, stored, at=row.allowance_updated_at)
    await db.flush()
    # At or near the limit while holding claims: one automatic handoff request per claim. It runs in a
    # savepoint and never fails the seat call that reported the allowance.
    try:
        async with db.begin_nested():
            await request_handoffs_for_presence(db, row, session_key_hash(session_key))
    except Exception:  # noqa: BLE001 - the model call must not depend on the board
        logger.warning("Automatic handoff request failed for one session; the seat call continues", exc_info=True)


async def stop_presence(db: AsyncSession, session_key: str) -> None:
    row = await _find(db, session_key)
    if row is None:
        return
    row.state = STATE_STOPPED
    row.stopped_at = row.stopped_at or utc_now()
    row.seat_credential_hash = None
    row.seat_credential_expires_at = None
    row.last_text = None  # Octryx Mobile: the phone's copy of the last answer ends with the session
    await db.flush()


__all__ = [
    "REASON_ALREADY_REGISTERED",
    "REASON_PROFILE_INVALID",
    "REASON_REGISTRATION_INVALID",
    "STATE_LIMIT_REACHED",
    "record_allowance",
    "register_session",
    "session_key_hash",
    "stop_presence",
    "touch_presence",
]
