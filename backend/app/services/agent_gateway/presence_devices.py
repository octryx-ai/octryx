"""Presence per person and device: the device key, the retention sweep and removal."""

from __future__ import annotations

import hashlib
import logging
from datetime import datetime

from sqlalchemy import delete, exists, not_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import AgentPresence, AuditLog, OAuthGrant, Session
from ...time_utils import utc_now
from ..agent_presence.entries import PRESENCE_RETENTION, retained
from .identity import GatewayIdentity

logger = logging.getLogger(__name__)

REMOVE_AUDIT_ACTION = "agent_gateway.presence.removed"


def _key(user_id: str, identity: str) -> str:
    return hashlib.sha256(f"{user_id}|{identity}".encode()).hexdigest()[:32]


async def device_key_for(db: AsyncSession, identity: GatewayIdentity) -> str:
    grant = await db.get(OAuthGrant, identity.grant_id) if identity.grant_id else None
    if grant is not None and grant.device_id:
        return _key(identity.user.id, f"device:{grant.device_id}")
    if identity.oauth_client_id:
        return _key(identity.user.id, f"client:{identity.oauth_client_id}")
    return _key(identity.user.id, f"grant:{identity.grant_id}")


async def registered_device_id(db: AsyncSession, identity: GatewayIdentity) -> str | None:
    grant = await db.get(OAuthGrant, identity.grant_id) if identity.grant_id else None
    return grant.device_id if grant is not None and grant.device_id else None


async def expire_presence(db: AsyncSession, *, now: datetime | None = None) -> int:
    from .session_lease import end_expired_sessions, expire_silent_sessions  # noqa: PLC0415
    from .session_orphans import end_orphaned_sessions  # noqa: PLC0415

    now = now or utc_now()
    await expire_silent_sessions(db, now)
    await end_expired_sessions(db, now)
    await end_orphaned_sessions(db, now)
    # A session another transaction holds stays open above; its presence waits for the next sweep too.
    still_open = exists().where(Session.id == AgentPresence.session_id, Session.status == "active",
                                Session.ended_at.is_(None))
    result = await db.execute(delete(AgentPresence).where(not_(retained(now)), not_(still_open)))
    count = int(result.rowcount or 0)
    await db.commit()
    if count:  # a system sweep: logged, not a per-person audit entry (audit rows need an actor)
        logger.info("agent_presence.expired deleted=%s retention_days=%s", count, PRESENCE_RETENTION.days)
    return count


async def remove_presence_entry(
    db: AsyncSession, *, project_id: str, entry: str, actor_id: str, may_remove_others: bool
) -> int:
    from .session_lease import end_removed_sessions  # noqa: PLC0415

    statement = select(AgentPresence).where(
        AgentPresence.project_id == project_id,
        AgentPresence.device_key == entry,
    )
    if not may_remove_others:
        statement = statement.where(AgentPresence.user_id == actor_id)
    rows = list((await db.execute(statement.with_for_update())).scalars().all())
    if not rows:
        return 0
    owner_id = rows[0].user_id
    await end_removed_sessions(db, rows, utc_now())
    for row in rows:
        await db.delete(row)
    db.add(AuditLog(
        user_id=actor_id,
        action=REMOVE_AUDIT_ACTION,
        resource_type="agent_presence",
        resource_id=entry,
        project_id=project_id,
        details={"workspace_id": project_id, "owner_user_id": owner_id, "sessions": len(rows),
                 "running_sessions": sum(1 for row in rows if row.stopped_at is None),
                 "by_other": owner_id != actor_id},
    ))
    await db.flush()
    return len(rows)


__all__ = [
    "REMOVE_AUDIT_ACTION",
    "device_key_for",
    "expire_presence",
    "registered_device_id",
    "remove_presence_entry",
]
