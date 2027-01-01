"""Replacing a partly parsed revision's spans with a complete parse. Runs in the parse step's transaction and never
commits. New spans continue the ordinals, so a key of a removed passage never resolves to different text."""

from __future__ import annotations

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ....models.project.knowledge_evidence import (
    OUTBOX_OPERATION_PROJECT_REVISION,
    OUTBOX_STATE_APPLIED,
    OUTBOX_STATE_PENDING,
    REVISION_STATE_REGISTERED,
    KnowledgeEvidenceSpan,
    KnowledgeProjectionOutboxEntry,
    KnowledgeSourceHead,
    KnowledgeSourceRevision,
)
from ....models.project.knowledge_parsing import KnowledgeSpanLocator
from ....time_utils import utc_now
from ..ingestion.parser_port import ParserError, ParserState
from ..ledger.lifecycle import load_head
from ..structured.reparse import drop_revision_facts
from ..temporal.replacement import detach_episodes, extraction_idle
from .recovery import is_dead_letter


async def revision_is_wanted(db: AsyncSession, project_id: str, revision_id: str) -> bool:
    wanted = await db.execute(
        select(KnowledgeSourceHead.source_id).where(
            KnowledgeSourceHead.project_id == project_id, KnowledgeSourceHead.wanted_revision_id == revision_id
        )
    )
    return wanted.first() is not None


async def _reopen_projection(db: AsyncSession, project_id: str, revision_id: str) -> bool:
    # A claimed projection still writes the old spans, and a dead-lettered one belongs to recovery: neither is touched.
    result = await db.execute(
        update(KnowledgeProjectionOutboxEntry)
        .where(
            KnowledgeProjectionOutboxEntry.project_id == project_id,
            KnowledgeProjectionOutboxEntry.revision_id == revision_id,
            KnowledgeProjectionOutboxEntry.operation == OUTBOX_OPERATION_PROJECT_REVISION,
            KnowledgeProjectionOutboxEntry.state.in_((OUTBOX_STATE_PENDING, OUTBOX_STATE_APPLIED)),
        )
        .values(
            state=OUTBOX_STATE_PENDING,
            attempt_count=0,
            projected_through_ordinal=0,
            next_attempt_at=utc_now(),
            last_failure=None,
            claimed_by=None,
            claimed_at=None,
            claimed_until=None,
            applied_at=None,
        )
    )
    if result.rowcount == 1:
        return True
    state = await db.scalar(select(KnowledgeProjectionOutboxEntry.state).where(
        KnowledgeProjectionOutboxEntry.project_id == project_id,
        KnowledgeProjectionOutboxEntry.revision_id == revision_id,
        KnowledgeProjectionOutboxEntry.operation == OUTBOX_OPERATION_PROJECT_REVISION,
    ))
    if state is None or is_dead_letter(state):
        raise ParserError(ParserState.UNAVAILABLE, "projection_requires_recovery")
    return False


async def remove_replaced_spans(db: AsyncSession, project_id: str, revision_id: str) -> int | None:
    if not await extraction_idle(db, project_id, revision_id):
        return None
    if not await _reopen_projection(db, project_id, revision_id):
        return None
    source_id = (
        await db.execute(
            select(KnowledgeSourceRevision.source_id).where(
                KnowledgeSourceRevision.id == revision_id, KnowledgeSourceRevision.project_id == project_id
            )
        )
    ).scalar_one()
    head = await load_head(db, project_id, source_id)
    # A previously loaded ORM object may predate the row lock.
    await db.refresh(head, with_for_update=True)
    if head.wanted_revision_id != revision_id:
        # A newer upload or a removal won since the check: the caller rolls back, and the retry keeps the old spans.
        raise ParserError(ParserState.UNAVAILABLE, "revision_changed")
    last = (
        await db.execute(
            select(func.max(KnowledgeEvidenceSpan.span_ordinal)).where(
                KnowledgeEvidenceSpan.revision_id == revision_id, KnowledgeEvidenceSpan.project_id == project_id
            )
        )
    ).scalar_one_or_none()
    await detach_episodes(db, project_id, revision_id)
    for model in (KnowledgeSpanLocator, KnowledgeEvidenceSpan):
        await db.execute(delete(model).where(model.revision_id == revision_id, model.project_id == project_id))
    # Same transaction: no structured fact outlives the spans it cites. Settling the projection asks for the rebuild.
    await drop_revision_facts(db, project_id, revision_id)
    # Not served until its new spans are projected; settling it again also makes its embedding owed again.
    if head.current_revision_id == revision_id:
        head.current_revision_id = None
    await db.execute(
        update(KnowledgeSourceRevision)
        .where(KnowledgeSourceRevision.id == revision_id, KnowledgeSourceRevision.project_id == project_id)
        .values(state=REVISION_STATE_REGISTERED)
    )
    return int(last or 0)


__all__ = ["remove_replaced_spans", "revision_is_wanted"]
