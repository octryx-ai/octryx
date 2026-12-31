"""Transactional-outbox claim, retry, and dead-letter transitions. The exact installed lease deadline is the ownership
token of a claim."""

from __future__ import annotations

import os
from dataclasses import replace
from datetime import timedelta

from sqlalchemy import Row, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ....models.project.knowledge_evidence import (
    ALL_OUTBOX_OPERATIONS,
    ALL_PROJECTION_FAILURES,
    OUTBOX_OPERATION_PARSE_REVISION,
    OUTBOX_STATE_CLAIMED,
    OUTBOX_STATE_DEAD_LETTER,
    OUTBOX_STATE_PENDING,
    PROJECTION_FAILURE_UNAVAILABLE,
    KnowledgeProjectionOutboxEntry,
)
from ....time_utils import utc_now
from ..ledger.errors import EvidenceLedgerContractError
from .outbox_lease import (
    DEFAULT_LEASE_SECONDS,
    LEASE_LOST,
    MAX_CLAIMED_BY_CHARS,
    MAX_LEASE_SECONDS,
    ClaimedProjection,
    _backoff_seconds,
    _owned_transition,
    logger,
)


def _operations() -> frozenset[str]:
    # Partition before LIMIT so unrelated work cannot starve either consumer.
    role = os.getenv("OCTRYX_PROJECTION_ROLE", "all")
    if role == "all":
        return ALL_OUTBOX_OPERATIONS
    if role == "parse":
        return frozenset({OUTBOX_OPERATION_PARSE_REVISION})
    if role == "index":
        return ALL_OUTBOX_OPERATIONS - {OUTBOX_OPERATION_PARSE_REVISION}
    raise EvidenceLedgerContractError()


async def claim_next(
    db: AsyncSession,
    *,
    worker_id: str,
    lease_seconds: int = DEFAULT_LEASE_SECONDS,
    project_id: str | None = None,
) -> ClaimedProjection | None:
    if type(worker_id) is not str or not 0 < len(worker_id) <= MAX_CLAIMED_BY_CHARS:
        raise EvidenceLedgerContractError()
    if type(lease_seconds) is not int or not 0 < lease_seconds <= MAX_LEASE_SECONDS:
        raise EvidenceLedgerContractError()
    now = utc_now()
    statement = (
        select(
            KnowledgeProjectionOutboxEntry.id,
            KnowledgeProjectionOutboxEntry.project_id,
            KnowledgeProjectionOutboxEntry.revision_id,
            KnowledgeProjectionOutboxEntry.operation,
            KnowledgeProjectionOutboxEntry.state,
            KnowledgeProjectionOutboxEntry.attempt_count,
            KnowledgeProjectionOutboxEntry.max_attempts,
            KnowledgeProjectionOutboxEntry.projected_through_ordinal,
            KnowledgeProjectionOutboxEntry.claimed_by,
            KnowledgeProjectionOutboxEntry.claimed_at,
            KnowledgeProjectionOutboxEntry.claimed_until,
        )
        .where(
            KnowledgeProjectionOutboxEntry.operation.in_(_operations()),
            KnowledgeProjectionOutboxEntry.next_attempt_at <= now,
            or_(
                KnowledgeProjectionOutboxEntry.state == OUTBOX_STATE_PENDING,
                # An expired lease is reclaimable: a crashed projector must not
                # strand the entry it was holding.
                (KnowledgeProjectionOutboxEntry.state == OUTBOX_STATE_CLAIMED)
                & (KnowledgeProjectionOutboxEntry.claimed_until <= now),
            ),
        )
        .order_by(KnowledgeProjectionOutboxEntry.next_attempt_at, KnowledgeProjectionOutboxEntry.id)
        .limit(8)
    )
    if project_id is not None:
        statement = statement.where(KnowledgeProjectionOutboxEntry.project_id == project_id)

    for row in (await db.execute(statement)).all():
        claimed = await _claim(db, row, worker_id=worker_id, lease_seconds=lease_seconds)
        if claimed is not None:
            return claimed
    return None


async def _claim(
    db: AsyncSession, row: Row, *, worker_id: str, lease_seconds: int
) -> ClaimedProjection | None:
    now = utc_now()
    entry = KnowledgeProjectionOutboxEntry
    # A competing worker can claim, fail and return the row to pending after our candidate read.
    statement = update(entry).where(
        entry.id == row.id,
        entry.operation == row.operation,
        entry.state == row.state,
        entry.next_attempt_at <= now,
        entry.claimed_at == row.claimed_at,
        entry.claimed_by == row.claimed_by,
        entry.claimed_until == row.claimed_until,
        entry.attempt_count == row.attempt_count,
        entry.max_attempts == row.max_attempts,
        entry.projected_through_ordinal == row.projected_through_ordinal,
    )
    lease_until = now + timedelta(seconds=lease_seconds)
    attempts = row.attempt_count
    if row.state == OUTBOX_STATE_CLAIMED:
        statement = statement.where(entry.claimed_until <= now)
        if row.operation == OUTBOX_OPERATION_PARSE_REVISION:
            # A parser worker that repeatedly dies before it can report a failure must exhaust its budget too.
            attempts += 1
            statement = statement.values(attempt_count=attempts, last_failure=PROJECTION_FAILURE_UNAVAILABLE)
            if attempts >= row.max_attempts:
                await db.execute(statement.values(state=OUTBOX_STATE_DEAD_LETTER, claimed_until=None))
                await db.commit()
                return None
    result = await db.execute(statement.values(
        state=OUTBOX_STATE_CLAIMED, claimed_by=worker_id, claimed_at=now, claimed_until=lease_until,
    ))
    await db.commit()
    if result.rowcount != 1:
        return None
    return ClaimedProjection(
        entry_id=row.id,
        project_id=row.project_id,
        revision_id=row.revision_id,
        operation=row.operation,
        attempt_count=attempts,
        max_attempts=row.max_attempts,
        claimed_by=worker_id,
        projected_through_ordinal=row.projected_through_ordinal,
        lease_until=lease_until,
    )


async def renew_lease(
    db: AsyncSession, claimed: ClaimedProjection, *, lease_seconds: int = DEFAULT_LEASE_SECONDS
) -> ClaimedProjection | str:
    # Callers must keep the returned claim: the previous value's deadline is stale and its transitions are refused.
    if type(claimed) is not ClaimedProjection:
        raise EvidenceLedgerContractError()
    if type(lease_seconds) is not int or not 0 < lease_seconds <= MAX_LEASE_SECONDS:
        raise EvidenceLedgerContractError()
    renewed_until = utc_now() + timedelta(seconds=lease_seconds)
    owned = await _owned_transition(db, claimed, {"claimed_until": renewed_until})
    if not owned:
        return LEASE_LOST
    await db.commit()
    return replace(claimed, lease_until=renewed_until)



async def mark_failed(db: AsyncSession, claimed: ClaimedProjection, failure: str) -> str:
    if type(claimed) is not ClaimedProjection:
        raise EvidenceLedgerContractError()
    if failure not in ALL_PROJECTION_FAILURES:
        # Only the fixed tokens are persistable, so no server text can be stored.
        raise EvidenceLedgerContractError()
    attempts = claimed.attempt_count + 1
    exhausted = attempts >= claimed.max_attempts
    state = OUTBOX_STATE_DEAD_LETTER if exhausted else OUTBOX_STATE_PENDING
    next_attempt_at = utc_now() + timedelta(seconds=_backoff_seconds(attempts))
    owned = await _owned_transition(
        db,
        claimed,
        {
            "state": state,
            "attempt_count": attempts,
            "last_failure": failure,
            "next_attempt_at": next_attempt_at,
            "claimed_until": None,
        },
    )
    if not owned:
        return LEASE_LOST
    await db.commit()
    logger.warning(
        "Knowledge projection attempt failed: state=%s failure=%s attempts=%d workspace=%s",
        state,
        failure,
        attempts,
        claimed.project_id,
    )
    return state


__all__ = [
    "claim_next",
    "mark_failed",
    "renew_lease",
]
