"""The processing status of a revision, read from its outbox obligations: what was converted and what is indexed."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ....models.project.knowledge_evidence import (
    OUTBOX_OPERATION_PARSE_REVISION,
    OUTBOX_OPERATION_PROJECT_REVISION,
    OUTBOX_STATE_APPLIED,
    PROJECTION_FAILURE_PARSER_PARTIAL,
    KnowledgeProjectionOutboxEntry,
)
from .recovery import is_dead_letter


class StepStatus(StrEnum):
    NOT_REQUIRED = "not_required"
    PENDING = "pending"
    # Pending again while the spans of an earlier, partial parse stay in the ledger.
    REPROCESSING = "reprocessing"
    COMPLETE = "complete"
    PARTIAL = "partial"
    FAILED = "failed"


@dataclass(frozen=True, slots=True)
class RevisionProcessing:
    parse: StepStatus
    index: StepStatus
    # Fixed failure tokens (``ALL_PROJECTION_FAILURES``), never a server message.
    parse_failure: str | None = None
    index_failure: str | None = None

    def as_dict(self) -> dict[str, str | None]:
        return {
            "parse": self.parse.value,
            "parse_failure": self.parse_failure,
            "index": self.index.value,
            "index_failure": self.index_failure,
        }


_NOT_OWED = RevisionProcessing(StepStatus.NOT_REQUIRED, StepStatus.PENDING)


def _step(state: str, failure: str | None) -> StepStatus:
    if state == OUTBOX_STATE_APPLIED:
        return StepStatus.PARTIAL if failure == PROJECTION_FAILURE_PARSER_PARTIAL else StepStatus.COMPLETE
    return StepStatus.FAILED if is_dead_letter(state) else StepStatus.PENDING


def _processing(parse: tuple[str, str | None] | None, project: tuple[str, str | None] | None) -> RevisionProcessing:
    parse_status = StepStatus.NOT_REQUIRED if parse is None else _step(*parse)
    if parse_status is StepStatus.PENDING and project is not None:
        # The first parse creates the projection obligation, so a pending parse beside one is a repeat.
        parse_status = StepStatus.REPROCESSING
    return RevisionProcessing(
        parse=parse_status,
        index=StepStatus.PENDING if project is None else _step(*project),
        parse_failure=parse[1] if parse else None,
        index_failure=project[1] if project else None,
    )


async def revision_processing(
    db: AsyncSession, project_id: str, revision_ids: tuple[str, ...]
) -> dict[str, RevisionProcessing]:
    if not revision_ids:
        return {}
    rows = await db.execute(
        select(
            KnowledgeProjectionOutboxEntry.revision_id,
            KnowledgeProjectionOutboxEntry.operation,
            KnowledgeProjectionOutboxEntry.state,
            KnowledgeProjectionOutboxEntry.last_failure,
        ).where(
            KnowledgeProjectionOutboxEntry.project_id == project_id,
            KnowledgeProjectionOutboxEntry.revision_id.in_(revision_ids),
            KnowledgeProjectionOutboxEntry.operation.in_(
                (OUTBOX_OPERATION_PARSE_REVISION, OUTBOX_OPERATION_PROJECT_REVISION)
            ),
        )
    )
    steps: dict[str, dict[str, tuple[str, str | None]]] = {}
    for revision_id, operation, state, failure in rows.all():
        steps.setdefault(revision_id, {})[operation] = (state, failure)
    found = {
        revision_id: _processing(
            owed.get(OUTBOX_OPERATION_PARSE_REVISION), owed.get(OUTBOX_OPERATION_PROJECT_REVISION)
        )
        for revision_id, owed in steps.items()
    }
    return {revision_id: found.get(revision_id, _NOT_OWED) for revision_id in revision_ids}


__all__ = ["RevisionProcessing", "StepStatus", "revision_processing"]
