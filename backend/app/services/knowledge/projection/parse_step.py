"""One parse step. The outbox transition commits the task, OCR decision or spans with the lease check."""

from __future__ import annotations

import asyncio
import os
import uuid
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.knowledge.ledger.obligations import ensure_projection

from ....models.project.knowledge_evidence import (
    KnowledgeEvidenceSource,
    KnowledgeEvidenceSpan,
    KnowledgeSourceRevision,
)
from ....models.project.knowledge_parsing import KnowledgeParseTask, KnowledgeSpanLocator
from ....time_utils import utc_now
from ...knowledge_contracts.workspace import WorkspaceId
from ..ingestion.docling_document import parse_document
from ..ingestion.ocr_choice import PROBE_PAGES, OcrSetting, decided_version, needs_ocr, ocr_setting
from ..ingestion.parser_port import (
    ConversionStatus,
    ParsedDocument,
    ParserError,
    ParserResultUnusableError,
    ParserState,
    TaskStatus,
)
from ..ingestion.spans import derive_evidence_key, derive_located_citation
from ..ledger.errors import EvidenceLedgerError, EvidenceRecordNotFoundError
from ..objects import KnowledgeObjectError
from ..objects.source_object import SourceObjectRef
from ..runtime import EvidenceRuntime
from .outbox_lease import ClaimedProjection
from .span_replacement import remove_replaced_spans, revision_is_wanted

PARSE_POLL_SECONDS = 10
MAX_PARSE_WAIT_ENV = "OCTRYX_KNOWLEDGE_MAX_PARSE_WAIT_MINUTES"
DEFAULT_MAX_PARSE_WAIT_MINUTES = 45
MAX_PARSE_WAIT_BOUNDS = (5, 240)


@dataclass(frozen=True, slots=True)
class ParsedRevision:
    # The spans this run wrote, and whether the revision's spans now cover the whole document.
    spans_written: int
    conversion: ConversionStatus


def max_parse_wait(environ: Mapping[str, str] = os.environ) -> timedelta:
    # A value out of bounds is ``needs_configuration``, never a silent default.
    raw = (environ.get(MAX_PARSE_WAIT_ENV) or "").strip()
    if not raw:
        return timedelta(minutes=DEFAULT_MAX_PARSE_WAIT_MINUTES)
    low, high = MAX_PARSE_WAIT_BOUNDS
    if not raw.isdigit() or not low <= int(raw) <= high:
        raise ParserError(ParserState.NEEDS_CONFIGURATION, "max_parse_wait_invalid")
    return timedelta(minutes=int(raw))


async def _revision(db: AsyncSession, claim: ClaimedProjection):
    row = (
        await db.execute(
            select(
                KnowledgeSourceRevision.media_type,
                KnowledgeSourceRevision.object_bucket,
                KnowledgeSourceRevision.object_key,
                KnowledgeSourceRevision.object_version_id,
                KnowledgeSourceRevision.content_sha256,
                KnowledgeSourceRevision.parser_name,
                KnowledgeSourceRevision.parser_version,
                KnowledgeSourceRevision.parser_sandbox,
                KnowledgeSourceRevision.revision_ordinal,
                KnowledgeEvidenceSource.display_title,
                KnowledgeSourceRevision.span_count,
            )
            .join(KnowledgeEvidenceSource, KnowledgeEvidenceSource.id == KnowledgeSourceRevision.source_id)
            .where(
                KnowledgeSourceRevision.id == claim.revision_id,
                KnowledgeSourceRevision.project_id == claim.project_id,
            )
        )
    ).first()
    if row is None:
        raise EvidenceRecordNotFoundError()
    return row


async def _task(db: AsyncSession, claim: ClaimedProjection) -> KnowledgeParseTask | None:
    return (
        await db.execute(
            select(KnowledgeParseTask).where(
                KnowledgeParseTask.revision_id == claim.revision_id,
                KnowledgeParseTask.project_id == claim.project_id,
            )
        )
    ).scalar_one_or_none()


class DiscardTaskError(ParserError):
    def __init__(self, state: ParserState, reason: str, task_ref: str) -> None:
        super().__init__(state, reason)
        self.task_ref = task_ref


async def forget_task(db: AsyncSession, claim: ClaimedProjection, task_ref: str) -> None:
    await db.execute(
        delete(KnowledgeParseTask).where(
            KnowledgeParseTask.revision_id == claim.revision_id,
            KnowledgeParseTask.project_id == claim.project_id,
            KnowledgeParseTask.task_ref == task_ref,
        )
    )


async def _submit(
    db: AsyncSession, runtime: EvidenceRuntime, workspace: WorkspaceId, claim, revision, ocr: OcrSetting,
    hold_lease: Callable[[], Awaitable[bool]],
) -> None:
    ref = SourceObjectRef(bucket=revision[1], key=revision[2], version_id=revision[3], content_sha256=revision[4])
    try:
        data = await runtime.object_store.get_verified(workspace, ref)
    except KnowledgeObjectError:
        raise ParserError(ParserState.UNAVAILABLE, "original_unreadable") from None
    if not await hold_lease():
        return
    if ocr == OcrSetting.AUTO:  # the text-layer probe: OCR off, the first pages only
        task_ref = await runtime.parser.submit(data, revision[0], do_ocr=False, page_range=(1, PROBE_PAGES))
    else:
        task_ref = await runtime.parser.submit(data, revision[0], do_ocr=ocr == OcrSetting.ON)
    db.add(KnowledgeParseTask(revision_id=claim.revision_id, project_id=claim.project_id, task_ref=task_ref))


async def parse_revision_step(
    db: AsyncSession,
    *,
    runtime: EvidenceRuntime,
    workspace: WorkspaceId,
    claim: ClaimedProjection,
    hold_lease: Callable[[], Awaitable[bool]],
) -> ParsedRevision | None:
    parser = runtime.parser
    if parser is None:
        raise ParserError(ParserState.NEEDS_CONFIGURATION, runtime.parser_unavailable_reason)
    revision = await _revision(db, claim)
    identity = parser.identity
    ocr = ocr_setting(revision[6], identity.version)
    if (revision[5], revision[7]) != (identity.name, identity.sandbox) or ocr is None:
        raise ParserError(ParserState.CONTRACT_VIOLATION, "parser_identity")

    wait = max_parse_wait()
    task = await _task(db, claim)
    if task is None:
        await _submit(db, runtime, workspace, claim, revision, ocr, hold_lease)
        return None
    status = await parser.poll(task.task_ref)
    if status == TaskStatus.PENDING:
        if utc_now() - task.submitted_at > wait:
            # Still running, and the sandbox cannot cancel it: the task is kept, so the retry polls it
            # again instead of piling a second full parse of this revision onto the sandbox.
            raise ParserError(ParserState.UNAVAILABLE, "timeout")
        return None
    if status != TaskStatus.SUCCESS:
        # Lost and failed tasks are both submitted afresh by the next attempt.
        state = ParserState.REFUSED if status == TaskStatus.FAILURE else ParserState.UNAVAILABLE
        raise DiscardTaskError(state, status.value, task.task_ref)

    task_ref = task.task_ref
    try:
        document = await parser.result(task_ref)
    except ParserResultUnusableError as error:
        # Kept, the task would be polled for the same answer and hold the parser awake through every backoff.
        raise DiscardTaskError(error.state, error.reason, task_ref) from None
    if type(document) is not ParsedDocument:
        raise ParserError(ParserState.CONTRACT_VIOLATION, "document")
    if ocr == OcrSetting.AUTO:
        if await hold_lease():
            await _decide_ocr(db, claim, identity.version, document.content, task_ref)
        return None  # the next run submits the full parse with the decided setting
    try:
        located = await asyncio.to_thread(parse_document, document.content)
    except EvidenceLedgerError:
        # An empty document, or more spans than a revision may hold: this document, not the sandbox.
        raise DiscardTaskError(ParserState.REFUSED, "document_not_citable", task_ref) from None
    if not await hold_lease():
        return None
    if revision[10]:
        return await _replace_spans(db, claim, revision, located, task_ref, document.conversion)
    await _write_spans(db, claim, revision, located, task_ref)
    await ensure_projection(db, claim.project_id, claim.revision_id)
    return ParsedRevision(len(located), document.conversion)


async def _replace_spans(
    db: AsyncSession, claim: ClaimedProjection, revision, located, task_ref: str, conversion: ConversionStatus
) -> ParsedRevision | None:
    # The revision already serves a partial parse. Only a complete one replaces it, and only while the source still
    # says this revision; otherwise the served spans and their citations stay as they are.
    if conversion is ConversionStatus.PARTIAL or not await revision_is_wanted(db, claim.project_id, claim.revision_id):
        await forget_task(db, claim, task_ref)
        return ParsedRevision(0, ConversionStatus.PARTIAL)
    removed_through = await remove_replaced_spans(db, claim.project_id, claim.revision_id)
    if removed_through is None:
        return None  # its projection is running: the task is kept and the next poll tries again
    await _write_spans(db, claim, revision, located, task_ref, after_ordinal=removed_through)
    return ParsedRevision(len(located), conversion)


async def _write_spans(
    db: AsyncSession, claim: ClaimedProjection, revision, located, task_ref: str, *, after_ordinal: int = 0
) -> None:
    _add_spans(db, claim, revision, located, after_ordinal)
    await db.execute(
        update(KnowledgeSourceRevision)
        .where(KnowledgeSourceRevision.id == claim.revision_id, KnowledgeSourceRevision.project_id == claim.project_id)
        .values(span_count=len(located))
    )
    await forget_task(db, claim, task_ref)


async def _decide_ocr(
    db: AsyncSession, claim: ClaimedProjection, parser_version: str, probe: dict, task_ref: str
) -> None:
    await db.execute(
        update(KnowledgeSourceRevision)
        .where(KnowledgeSourceRevision.id == claim.revision_id, KnowledgeSourceRevision.project_id == claim.project_id)
        .values(parser_version=decided_version(parser_version, needs_ocr(probe)))
    )
    await forget_task(db, claim, task_ref)


def _add_spans(db: AsyncSession, claim: ClaimedProjection, revision, located, after_ordinal: int) -> None:
    title, ordinal = revision[9], revision[8]
    for item in located:
        span = item.span
        span_ordinal = after_ordinal + span.span_ordinal
        db.add(
            KnowledgeEvidenceSpan(
                id=str(uuid.uuid4()),
                revision_id=claim.revision_id,
                project_id=claim.project_id,
                span_ordinal=span_ordinal,
                evidence_key=derive_evidence_key(claim.revision_id, span_ordinal),
                char_start=span.char_start,
                char_end=span.char_end,
                text=span.text,
                citation=derive_located_citation(
                    title,
                    ordinal,
                    page_start=item.page_start,
                    page_end=item.page_end,
                    section=item.section_path[-1] if item.section_path else None,
                ),
            )
        )
        db.add(
            KnowledgeSpanLocator(
                revision_id=claim.revision_id,
                span_ordinal=span_ordinal,
                project_id=claim.project_id,
                kind=item.kind,
                page_start=item.page_start,
                page_end=item.page_end,
                section_path=list(item.section_path),
            )
        )


__all__ = [
    "MAX_PARSE_WAIT_ENV", "PARSE_POLL_SECONDS", "DiscardTaskError", "ParsedRevision", "forget_task",
    "max_parse_wait", "parse_revision_step",
]
