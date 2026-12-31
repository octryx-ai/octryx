"""Collapse byte-identical PDF representations for one authorized search. Preserve direct citations."""

from __future__ import annotations

import logging

from sqlalchemy import exists, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ....models.project.knowledge_evidence import (
    OUTBOX_OPERATION_PARSE_REVISION,
    PROJECTION_FAILURE_PARSER_PARTIAL,
    KnowledgeProjectionOutboxEntry,
    KnowledgeRevisionScope,
    KnowledgeSourceRevision,
)
from ..access.authorization import AuthorizedWorkspace
from ..evidence_index.values import MAX_EXCLUDED_REVISIONS
from ..ingestion.docling_client import PARSER_NAME as PREFERRED_PARSER
from ..ingestion.ocr_choice import PDF_MEDIA_TYPE
from ..ledger.current_reads import current_revisions
from ..runtime import EvidenceRuntime
from .vector_coverage import fully_embedded_revisions

logger = logging.getLogger(__name__)

SUPERSEDED_PARSER = "pymupdf"


def _current_pdfs(authorized: AuthorizedWorkspace):
    project_id = authorized.project_id
    partial = exists().where(
        KnowledgeProjectionOutboxEntry.revision_id == KnowledgeSourceRevision.id,
        KnowledgeProjectionOutboxEntry.project_id == project_id,
        KnowledgeProjectionOutboxEntry.operation == OUTBOX_OPERATION_PARSE_REVISION,
        KnowledgeProjectionOutboxEntry.last_failure == PROJECTION_FAILURE_PARSER_PARTIAL,
    )
    statement = (
        current_revisions(project_id, authorized.principal_keys)
        .with_only_columns(
            KnowledgeSourceRevision.id.label("revision_id"),
            KnowledgeSourceRevision.content_sha256.label("digest"),
            KnowledgeSourceRevision.span_count.label("span_count"),
            KnowledgeSourceRevision.parser_name.label("parser"),
            KnowledgeSourceRevision.created_at.label("created"),
            func.count().over(partition_by=KnowledgeSourceRevision.content_sha256).label("copies"),
            maintain_column_froms=True,
        )
        .where(
            KnowledgeSourceRevision.parser_name.in_((SUPERSEDED_PARSER, PREFERRED_PARSER)),
            KnowledgeSourceRevision.content_sha256 != "",
            ~partial,
            KnowledgeSourceRevision.media_type == PDF_MEDIA_TYPE,
            KnowledgeSourceRevision.span_count > 0,
        )
    )
    return statement.subquery()


async def superseded_revisions(
    db: AsyncSession,
    authorized: AuthorizedWorkspace,
    products: tuple[str, ...],
    version: str | None,
    *,
    vector_runtime: EvidenceRuntime | None = None,
) -> tuple[str, ...]:
    # ``vector_runtime`` is set for a vector search: only a fully embedded preferred revision then replaces another.
    pdf = _current_pdfs(authorized)
    rows = await db.execute(
        select(pdf, KnowledgeRevisionScope.products, KnowledgeRevisionScope.version)
        .outerjoin(
            KnowledgeRevisionScope,
            (KnowledgeRevisionScope.revision_id == pdf.c.revision_id)
            & (KnowledgeRevisionScope.project_id == authorized.project_id),
        )
        .where(pdf.c.copies > 1)
        .order_by(pdf.c.digest, (pdf.c.parser == PREFERRED_PARSER).desc(),
                  pdf.c.span_count.desc(), pdf.c.created.desc(), pdf.c.revision_id)
    )
    # Partial parses and out-of-scope copies cannot displace a readable result.
    groups: dict[str, list] = {}
    for row in rows:
        if products and not set(products).intersection(row.products or ()):
            continue
        if version is not None and version != row.version:
            continue
        groups.setdefault(row.digest, []).append(row)
    copies = [group for group in groups.values() if len(group) > 1]
    complete = None
    if vector_runtime is not None:
        counts = {row.revision_id: row.span_count for group in copies for row in group}
        complete = await fully_embedded_revisions(vector_runtime, authorized, counts)
    excluded = set()
    for group in copies:
        winner = next((row for row in group if complete is None or row.revision_id in complete), None)
        if winner is None:
            continue
        for row in group:
            if row.revision_id == winner.revision_id:
                continue
            if row.parser == winner.parser or winner.parser == PREFERRED_PARSER:
                excluded.add(row.revision_id)
    found = sorted(excluded)
    if len(found) > MAX_EXCLUDED_REVISIONS:
        logger.warning(
            "Knowledge duplicate PDF revisions exceed the bound: count=%d workspace=%s",
            len(found),
            authorized.project_id,
        )
    return tuple(found[:MAX_EXCLUDED_REVISIONS])


__all__ = ["SUPERSEDED_PARSER", "superseded_revisions"]
