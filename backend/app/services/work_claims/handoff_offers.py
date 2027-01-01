"""Offering a claim on: when its holder nears the usage limit, one request per claim and the next fitting agent."""

from __future__ import annotations

import uuid
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import AgentBoardMessage, AgentPresence, Project, WorkItem, WorkItemClaim
from ...time_utils import utc_now
from ..workspace_access.memberships import get_project_access_details
from .agent_session import STATE_LIMIT_REACHED, session_key_hash
from .handoff_policy import ADMIN_ROLES, MODE_AUTO, REQUESTERS_ADMINS, HandoffPolicy, effective_handoff_policy
from .session_claims import live_session_claims

AUTO_REQUEST_SEVEN_DAY_PCT = 90.0
STALE_AFTER = timedelta(minutes=10)
PROFILE_GOVERNED = "governed"
AUTHOR_SYSTEM = "system"
AUTO_BODY = (
    "Automatic handoff request: the agent session holding {key} is at or near its usage limit. "
    "A member with spare allowance may request a takeover."
)


async def workspace_handoff_policy(db: AsyncSession, project_id: str) -> HandoffPolicy:
    project = await db.get(Project, project_id)
    return effective_handoff_policy(project.config if project is not None else None)


def needs_handoff(presence: AgentPresence, threshold: float = AUTO_REQUEST_SEVEN_DAY_PCT) -> bool:
    seven_day = presence.seven_day_pct
    return presence.state == STATE_LIMIT_REACHED or (seven_day is not None and seven_day >= threshold)


def requester_has_spare(presence: AgentPresence | None, policy: HandoffPolicy) -> bool:
    if presence is None or presence.stopped_at is not None or presence.state == STATE_LIMIT_REACHED:
        return False
    if presence.last_seen_at is None or utc_now() - presence.last_seen_at > STALE_AFTER:
        return False
    if presence.seven_day_pct is None:
        return presence.profile == PROFILE_GOVERNED
    return presence.seven_day_pct <= 100 - policy.require_spare_pct


async def requester_allowed(db: AsyncSession, user_id: str, project_id: str, policy: HandoffPolicy) -> bool:
    access = await get_project_access_details(user_id, db)
    role = next((entry.get("role") for entry in access if str(entry["id"]) == project_id), None)
    if role is None:
        return False
    return role in ADMIN_ROLES if policy.allowed_requesters == REQUESTERS_ADMINS else True


def _used(row: AgentPresence) -> float:
    known = [value for value in (row.five_hour_pct, row.seven_day_pct) if value is not None]
    return max(known) if known else 0.0


async def pick_requester(
    db: AsyncSession, claim: WorkItemClaim, policy: HandoffPolicy, *, exclude: frozenset[str] = frozenset()
) -> AgentPresence | None:
    sessions = (
        await db.execute(
            select(AgentPresence).where(AgentPresence.project_id == claim.project_id,
                                        AgentPresence.stopped_at.is_(None))
        )
    ).scalars().all()
    candidates = []
    for row in sessions:
        if session_key_hash(row.session_key) in {claim.holder_ref_hash, *exclude} or row.user_id is None:
            continue
        if requester_has_spare(row, policy) and await requester_allowed(db, row.user_id, claim.project_id, policy):
            candidates.append(row)
    if not candidates:
        return None
    return min(candidates, key=lambda row: (_used(row), -(row.last_seen_at.timestamp() if row.last_seen_at else 0)))


async def make_offer(db: AsyncSession, claim: WorkItemClaim, policy: HandoffPolicy) -> str | None:
    history = [value for value in (claim.offer_history or []) if isinstance(value, str)]
    candidate = await pick_requester(db, claim, policy, exclude=frozenset(history))
    offered = session_key_hash(candidate.session_key) if candidate is not None else None
    claim.offer_agent_hash = offered
    claim.offer_at = utc_now()
    claim.offer_history = history + [offered] if offered else history
    await db.flush()
    return offered


async def post_automatic_request(
    db: AsyncSession, claim: WorkItemClaim, item: WorkItem | None, *, to_agent_hash: str | None = None
) -> bool:
    exists = await db.execute(
        select(AgentBoardMessage.id).where(
            AgentBoardMessage.claim_id == claim.id, AgentBoardMessage.author_type == AUTHOR_SYSTEM
        )
    )
    if exists.first() is not None:
        return False
    message = AgentBoardMessage(
        id=str(uuid.uuid4()),
        project_id=claim.project_id,
        work_item_id=claim.work_item_id,
        author_type=AUTHOR_SYSTEM,
        author_user_id=claim.holder_user_id,
        author_agent_hash=claim.holder_ref_hash,
        on_behalf_of_user_id=claim.holder_user_id,
        kind="handoff_request",
        to_role="admins",
        to_agent_hash=to_agent_hash,
        body=AUTO_BODY.format(key=item.source_key if item else "this work item"),
        options=[],
        created_at=utc_now(),
        claim_id=claim.id,
    )
    try:
        async with db.begin_nested():
            db.add(message)
            await db.flush()
    except IntegrityError:
        return False  # another request won the race: still exactly one per claim
    return True


async def request_handoffs_for_presence(db: AsyncSession, presence: AgentPresence, ref_hash: str) -> int:
    policy = await workspace_handoff_policy(db, presence.project_id)
    auto = policy.mode == MODE_AUTO
    threshold = policy.auto_threshold_pct if auto else AUTO_REQUEST_SEVEN_DAY_PCT
    if presence.stopped_at is not None or not needs_handoff(presence, threshold):
        return 0
    created = 0
    for claim in await live_session_claims(db, ref_hash, presence.project_id):
        item = await db.get(WorkItem, claim.work_item_id)
        offered = await make_offer(db, claim, policy) if auto and claim.offer_agent_hash is None else None
        if await post_automatic_request(db, claim, item, to_agent_hash=offered):
            created += 1
    return created


__all__ = [
    "AUTHOR_SYSTEM",
    "STALE_AFTER",
    "make_offer",
    "needs_handoff",
    "pick_requester",
    "post_automatic_request",
    "request_handoffs_for_presence",
    "requester_allowed",
    "requester_has_spare",
    "workspace_handoff_policy",
]
