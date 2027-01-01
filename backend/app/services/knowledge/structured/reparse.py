"""Structured facts of a revision whose spans were replaced by a repeated parse. The revision id stays the same, so the
extraction ledger alone cannot tell. Runs in the caller's transaction and never commits."""

from __future__ import annotations

from sqlalchemy import String, cast, delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ....models.project.knowledge_evidence import KnowledgeEvidenceSpan, KnowledgeSourceHead
from ....models.project.knowledge_structured import (
    KnowledgeStructuredBuild,
    KnowledgeStructuredEdge,
    KnowledgeStructuredNode,
)
from ....time_utils import utc_now
from .build_states import STATE_PENDING, TRIGGER_SOURCE_SYNC
from .profile_types import LAYER_MANUAL
from .store_revisions import retire_revisions
from .store_types import WriteCounts


async def first_span_ordinal(db: AsyncSession, project_id: str, revision_id: str) -> int | None:
    return (
        await db.execute(
            select(func.min(KnowledgeEvidenceSpan.span_ordinal)).where(
                KnowledgeEvidenceSpan.project_id == project_id, KnowledgeEvidenceSpan.revision_id == revision_id
            )
        )
    ).scalar_one_or_none()


async def spans_unchanged(
    db: AsyncSession, *, project_id: str, source_id: str, revision_id: str, first_ordinal: int | None
) -> bool:
    # A replacement holds this row exclusively, so the answer stays true until the caller commits its facts.
    await db.execute(
        select(KnowledgeSourceHead.source_id)
        .where(KnowledgeSourceHead.source_id == source_id, KnowledgeSourceHead.project_id == project_id)
        .with_for_update(read=True)
    )
    return await first_span_ordinal(db, project_id, revision_id) == first_ordinal


async def drop_revision_facts(db: AsyncSession, project_id: str, revision_id: str) -> WriteCounts:
    stated = select(KnowledgeStructuredNode.node_id).where(
        KnowledgeStructuredNode.project_id == project_id, KnowledgeStructuredNode.revision_id == revision_id
    )
    linkage = await db.execute(
        delete(KnowledgeStructuredEdge)
        .where(
            KnowledgeStructuredEdge.project_id == project_id,
            KnowledgeStructuredEdge.revision_id.is_(None),
            or_(
                KnowledgeStructuredEdge.source_id.in_(stated),
                KnowledgeStructuredEdge.target_id.in_(stated),
                cast(KnowledgeStructuredEdge.citations, String).contains(revision_id, autoescape=True),
            ),
        )
        .execution_options(synchronize_session=False)
    )
    counts = await retire_revisions(db, project_id=project_id, revision_ids=[revision_id])
    return WriteCounts(
        removed_nodes=counts.removed_nodes, removed_edges=counts.removed_edges + int(linkage.rowcount or 0)
    )


async def stage_reparse_build(db: AsyncSession, project_id: str, revision_id: str) -> bool:
    first = await first_span_ordinal(db, project_id, revision_id)
    if first is None or first <= 1:
        return False  # its first parse: only a replacement starts above 1
    covers_manual = cast(KnowledgeStructuredBuild.layers, String).contains(f'"{LAYER_MANUAL}"', autoescape=True)
    profile = (
        await db.execute(
            select(KnowledgeStructuredBuild.profile)
            .where(KnowledgeStructuredBuild.project_id == project_id, covers_manual)
            .order_by(KnowledgeStructuredBuild.requested_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if profile is None:
        return False
    # Locked, so no worker claims it before this transaction makes the new spans current.
    pending = await db.execute(
        select(KnowledgeStructuredBuild.id)
        .where(
            KnowledgeStructuredBuild.project_id == project_id,
            KnowledgeStructuredBuild.state == STATE_PENDING,
            covers_manual,
        )
        .order_by(KnowledgeStructuredBuild.requested_at)
        .limit(1)
        .with_for_update()
    )
    if pending.first() is None:
        # The slice resolves the profile in force when it runs; this column only records the request.
        db.add(
            KnowledgeStructuredBuild(
                project_id=project_id, profile=profile, layers=[LAYER_MANUAL], trigger=TRIGGER_SOURCE_SYNC,
                state=STATE_PENDING, requested_at=utc_now(), report={},
            )
        )
    return True


__all__ = ["drop_revision_facts", "first_span_ordinal", "spans_unchanged", "stage_reparse_build"]
