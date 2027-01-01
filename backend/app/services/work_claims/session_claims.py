"""The claims one holder has on Work Items: read, renewed while its session lives, released when it ends."""

from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import WorkItemClaim
from ...time_utils import utc_now

KIND_GATEWAY_SESSION = "gateway_session"
DEFAULT_LEASE_SECONDS = 900
RELEASE_SESSION_STOPPED = "session_stopped"


async def live_session_claims(db: AsyncSession, ref_hash: str, project_id: str) -> list[WorkItemClaim]:
    statement = select(WorkItemClaim).where(
        WorkItemClaim.holder_kind == KIND_GATEWAY_SESSION,
        WorkItemClaim.holder_ref_hash == ref_hash,
        WorkItemClaim.project_id == project_id,
        WorkItemClaim.released_at.is_(None),
        WorkItemClaim.lease_until > utc_now(),
    )
    return list((await db.execute(statement)).scalars().all())


async def renew_gateway_claims(db: AsyncSession, ref_hash: str, now: datetime) -> None:
    rows = (
        await db.execute(
            select(WorkItemClaim).where(
                WorkItemClaim.holder_kind == KIND_GATEWAY_SESSION,
                WorkItemClaim.holder_ref_hash == ref_hash,
                WorkItemClaim.released_at.is_(None),
                WorkItemClaim.lease_until > now,
            )
        )
    ).scalars().all()
    for claim in rows:
        claim.lease_until = now + timedelta(seconds=claim.lease_seconds or DEFAULT_LEASE_SECONDS)


async def release_holder_claims(db: AsyncSession, *, kind: str, ref_hash: str, reason: str) -> int:
    rows = (
        await db.execute(
            select(WorkItemClaim).where(
                WorkItemClaim.holder_kind == kind,
                WorkItemClaim.holder_ref_hash == ref_hash,
                WorkItemClaim.released_at.is_(None),
            )
        )
    ).scalars().all()
    now = utc_now()
    for claim in rows:
        claim.released_at = now
        claim.release_reason = reason
    await db.flush()
    return len(rows)


__all__ = [
    "DEFAULT_LEASE_SECONDS",
    "KIND_GATEWAY_SESSION",
    "RELEASE_SESSION_STOPPED",
    "live_session_claims",
    "release_holder_claims",
    "renew_gateway_claims",
]
