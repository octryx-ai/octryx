"""The check before a revision becomes current: every span its ledger row promises was projected."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ....models.project.knowledge_evidence import KnowledgeEvidenceSpan, KnowledgeSourceRevision
from ..ledger.errors import EvidenceLedgerContractError
from .outbox_lease import ClaimedProjection


async def require_complete_projection(db: AsyncSession, claim: ClaimedProjection, projected_through: int) -> None:
    expected = (
        await db.execute(
            select(KnowledgeSourceRevision.span_count).where(
                KnowledgeSourceRevision.id == claim.revision_id, KnowledgeSourceRevision.project_id == claim.project_id
            )
        )
    ).scalar_one_or_none()
    count, first, last = (
        await db.execute(
            select(
                func.count(KnowledgeEvidenceSpan.id),
                func.min(KnowledgeEvidenceSpan.span_ordinal),
                func.max(KnowledgeEvidenceSpan.span_ordinal),
            ).where(
                KnowledgeEvidenceSpan.revision_id == claim.revision_id,
                KnowledgeEvidenceSpan.project_id == claim.project_id,
            )
        )
    ).one()
    if not count or count != expected or last - first + 1 != count or last != projected_through:
        raise EvidenceLedgerContractError()


__all__ = ["require_complete_projection"]
