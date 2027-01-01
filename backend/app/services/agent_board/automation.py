"""Available handoffs, offers that move on after their timeout, and the handoff nudge."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import AgentBoardMessage, AgentPresence, WorkItem, WorkItemClaim, WorkItemTakeover
from ...time_utils import utc_now
from ..work_claims.agent_session import STATE_LIMIT_REACHED
from ..work_claims.handoff_offers import AUTHOR_SYSTEM, make_offer, request_handoffs_for_presence
from ..work_claims.session_claims import live_session_claims
from .claim_values import iso
from .handoffs import latest_handoff

SPARE_BELOW_PCT = 80.0


async def refresh_offers(db: AsyncSession, project_id: str, policy: Any) -> None:
    from .takeover_status import STATUS_PENDING

    deadline = utc_now() - timedelta(minutes=policy.offer_timeout_minutes)
    stale = (
        await db.execute(
            select(WorkItemClaim).where(
                WorkItemClaim.project_id == project_id, WorkItemClaim.released_at.is_(None),
                WorkItemClaim.lease_until > utc_now(), WorkItemClaim.offer_agent_hash.is_not(None),
                WorkItemClaim.offer_at <= deadline,
            )
        )
    ).scalars().all()
    for claim in stale:
        requested = await db.execute(
            select(WorkItemTakeover.id).where(
                WorkItemTakeover.from_claim_id == claim.id, WorkItemTakeover.to_agent_hash == claim.offer_agent_hash,
                WorkItemTakeover.status == STATUS_PENDING,
            )
        )
        if requested.first() is None:
            await make_offer(db, claim, policy)


async def available_claims(db: AsyncSession, project_ids: list[str]) -> list[tuple[WorkItemClaim, WorkItem, Any]]:
    if not project_ids:
        return []
    rows = (
        await db.execute(
            select(WorkItemClaim, WorkItem, AgentBoardMessage.created_at)
            .join(AgentBoardMessage, AgentBoardMessage.claim_id == WorkItemClaim.id)
            .join(WorkItem, WorkItem.id == WorkItemClaim.work_item_id)
            .where(
                WorkItemClaim.project_id.in_(sorted(set(project_ids))),
                WorkItemClaim.released_at.is_(None),
                WorkItemClaim.lease_until > utc_now(),
                AgentBoardMessage.author_type == AUTHOR_SYSTEM,
            )
            .order_by(AgentBoardMessage.created_at.desc())
        )
    ).all()
    return [(claim, item, created_at) for claim, item, created_at in rows]


def has_spare_allowance(rows: list[AgentPresence]) -> bool:
    for row in rows:
        if row.stopped_at is not None:
            continue
        if row.state == STATE_LIMIT_REACHED:
            return False
        for value in (row.five_hour_pct, row.seven_day_pct):
            if value is not None and value >= SPARE_BELOW_PCT:
                return False
    return True


async def available_for_session(db: AsyncSession, presence: AgentPresence, ref_hash: str) -> dict[str, Any]:
    if not has_spare_allowance([presence]):
        return {"count": 0, "items": []}
    keys = [item.source_key for claim, item, _ in await available_claims(db, [presence.project_id])
            if claim.holder_ref_hash != ref_hash]
    return {"count": len(keys), "items": keys[:20]}


async def handoff_nudges(db: AsyncSession, ref_hash: str, project_id: str) -> list[dict[str, str]]:
    nudges = []
    for claim in await live_session_claims(db, ref_hash, project_id):
        handoff = await latest_handoff(db, claim.work_item_id)
        behind = handoff is None or (claim.last_write_at is not None and claim.last_write_at > handoff.created_at)
        if not behind:
            continue
        item = await db.get(WorkItem, claim.work_item_id)
        marker = f"{claim.id}:{iso(claim.last_write_at) or '-'}:{handoff.version if handoff else 0}"
        nudges.append({"work_item_key": item.source_key if item else claim.work_item_id, "marker": marker,
                       "kind": "update"})
    return nudges


async def handoff_offers(db: AsyncSession, agent_hash: str, project_id: str) -> list[dict[str, str]]:
    claims = (
        await db.execute(
            select(WorkItemClaim).where(
                WorkItemClaim.project_id == project_id, WorkItemClaim.offer_agent_hash == agent_hash,
                WorkItemClaim.released_at.is_(None), WorkItemClaim.lease_until > utc_now(),
            )
        )
    ).scalars().all()
    offers = []
    for claim in claims:
        item = await db.get(WorkItem, claim.work_item_id)
        offers.append({"work_item_key": item.source_key if item else claim.work_item_id,
                       "marker": f"offer:{claim.id}:{iso(claim.offer_at) or '-'}", "kind": "offer"})
    return offers


__all__ = [
    "SPARE_BELOW_PCT",
    "available_claims",
    "available_for_session",
    "handoff_nudges",
    "handoff_offers",
    "has_spare_allowance",
    "refresh_offers",
    "request_handoffs_for_presence",
]
