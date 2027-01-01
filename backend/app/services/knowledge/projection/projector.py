"""The outbox projector: applies one revision's spans to the Workspace Evidence index. Idempotent, bounded per run, and
never marks partial work applied."""

from __future__ import annotations

import asyncio
import logging

from sqlalchemy.ext.asyncio import AsyncSession

from ....models.project.knowledge_evidence import (
    OUTBOX_OPERATION_EMBED_REVISION,
    OUTBOX_OPERATION_EXTRACT_GRAPH,
    OUTBOX_OPERATION_PARSE_REVISION,
    OUTBOX_OPERATION_PROJECT_REVISION,
)
from ....time_utils import utc_now
from ...knowledge_contracts.workspace import WorkspaceId
from ..access.authorization import parse_workspace_id
from ..ingestion.parser_port import ConversionStatus
from ..ledger.errors import EvidenceLedgerContractError
from ..runtime import EvidenceRuntime
from .completeness import require_complete_projection
from .embedding_step import embed_revision_batch
from .failures import failure_token
from .outbox import claim_next, mark_failed, renew_lease
from .outbox_lease import DEFAULT_LEASE_SECONDS, LEASE_LOST, ClaimedProjection
from .outbox_transitions import mark_applied, mark_contended, mark_progress
from .parse_step import PARSE_POLL_SECONDS, DiscardTaskError, forget_task, parse_revision_step
from .projector_outcome import ProjectionOutcome, _RunLease, finished_outcome, projection_outcome
from .projector_spans import project_span_batch

logger = logging.getLogger(__name__)

# One span is one upsert call: the per-run bound is what keeps a large revision
# from turning one authorized request into thousands of sequential calls.
MAX_SPANS_PER_RUN = 100
# The wall-clock budget of one run. It bounds how long an authorized request can
# block on slow dependency calls; lease ownership is held by renewal, not by this
# value staying below the lease.
PROJECTION_RUN_TIMEOUT_SECONDS = 90
# Renew once the remaining lease falls to half the default lease. Renewal installs
# a full default lease again, so the margin is crossed at most once per lease
# period and a run cannot turn into one database write per span.
LEASE_RENEWAL_MARGIN_SECONDS = DEFAULT_LEASE_SECONDS // 2
# A graph extraction run renews its claim for its own, longer budget (temporal/extraction_step.py).
GRAPH_RUN_TIMEOUT_SECONDS = 360


def _run_budget(operation: str) -> int:
    return GRAPH_RUN_TIMEOUT_SECONDS if operation == OUTBOX_OPERATION_EXTRACT_GRAPH else PROJECTION_RUN_TIMEOUT_SECONDS


class EvidenceProjector:
    def __init__(self, runtime: EvidenceRuntime) -> None:
        if type(runtime) is not EvidenceRuntime:
            raise EvidenceLedgerContractError()
        self._runtime = runtime

    async def project_once(
        self, db: AsyncSession, *, worker_id: str, project_id: str | None = None
    ) -> ProjectionOutcome | None:
        claimed = await claim_next(db, worker_id=worker_id, project_id=project_id)
        if claimed is None:
            return None
        return await self.apply_claimed(db, claimed)

    async def apply_claimed(self, db: AsyncSession, claimed: ClaimedProjection) -> ProjectionOutcome:
        if type(claimed) is not ClaimedProjection:
            raise EvidenceLedgerContractError()
        if claimed.operation == OUTBOX_OPERATION_PARSE_REVISION:
            return await self._apply_parse(db, claimed)
        workspace = parse_workspace_id(claimed.project_id)
        lease = _RunLease(claimed)
        failure: str | None = None
        projected = 0
        last_ordinal = claimed.projected_through_ordinal
        more_pending = False
        outbox_state: str | None = None
        try:
            async with asyncio.timeout(_run_budget(claimed.operation)):
                projected, last_ordinal, more_pending = await self._project_batch(db, workspace, lease)
            outbox_state = await self._close_run(db, lease, last_ordinal, more_pending=more_pending)
        # Every dependency failure is deliberately reduced to a fixed token.
        except Exception as error:
            failure = failure_token(error)
        # Renewal replaced the claim value; the closing transitions must use the
        # newest one, or they would be refused as a stale generation.
        current = lease.claim
        if failure is not None:
            return self._outcome(current, 0, await mark_failed(db, current, failure), failure=failure)
        return finished_outcome(current, projected, outbox_state, more_pending=more_pending)

    async def _close_run(
        self, db: AsyncSession, lease: _RunLease, last_ordinal: int, *, more_pending: bool
    ) -> str:
        if lease.lost:
            # The renewal that would have kept this run's claim alive was
            # refused, so no transition is attempted at all.
            return LEASE_LOST
        if more_pending:
            return await mark_progress(db, lease.claim, last_ordinal)
        if lease.claim.operation == OUTBOX_OPERATION_PROJECT_REVISION:
            await require_complete_projection(db, lease.claim, last_ordinal)
        return await mark_applied(db, lease.claim, embed_current=self._runtime.embedding is not None)

    async def _apply_parse(self, db: AsyncSession, claimed: ClaimedProjection) -> ProjectionOutcome:
        # A failure rolls back the run's writes before the attempt is recorded: a half-written parse is never committed.
        lease = _RunLease(claimed)
        try:
            async with asyncio.timeout(PROJECTION_RUN_TIMEOUT_SECONDS):
                parsed = await parse_revision_step(
                    db,
                    runtime=self._runtime,
                    workspace=parse_workspace_id(claimed.project_id),
                    claim=claimed,
                    hold_lease=lambda: self._renew_for(db, lease, DEFAULT_LEASE_SECONDS),
                )
            if lease.lost:
                return self._outcome(lease.claim, 0, LEASE_LOST)
            if parsed is None:
                state = await mark_contended(db, lease.claim, retry_after_seconds=PARSE_POLL_SECONDS)
                return self._outcome(lease.claim, 0, state, deferred=state != LEASE_LOST)
            partial = parsed.conversion is ConversionStatus.PARTIAL
            state = await mark_applied(db, lease.claim, partial_parse=partial)
        except Exception as error:
            failure = failure_token(error)
            await db.rollback()
            if isinstance(error, DiscardTaskError):
                await forget_task(db, lease.claim, error.task_ref)
            return self._outcome(lease.claim, 0, await mark_failed(db, lease.claim, failure), failure=failure)
        if state != LEASE_LOST:
            logger.info(
                "Knowledge evidence revision parsed: spans=%d conversion=%s workspace=%s",
                parsed.spans_written,
                parsed.conversion.value,
                claimed.project_id,
            )
        return self._outcome(lease.claim, 0 if state == LEASE_LOST else parsed.spans_written, state)

    _outcome = staticmethod(projection_outcome)

    async def _project_batch(self, db: AsyncSession, workspace: WorkspaceId, lease: _RunLease) -> tuple[int, int, bool]:
        if lease.claim.operation == OUTBOX_OPERATION_EXTRACT_GRAPH:
            from ..temporal.extraction_step import EPISODE_LEASE_SECONDS, extract_graph_step

            return await extract_graph_step(
                db,
                runtime=self._runtime,
                claim=lease.claim,
                hold_lease=lambda: self._renew_for(db, lease, EPISODE_LEASE_SECONDS),
            )
        if lease.claim.operation == OUTBOX_OPERATION_EMBED_REVISION:
            return await embed_revision_batch(
                db,
                runtime=self._runtime,
                workspace=workspace,
                claim=lease.claim,
                hold_lease=lambda: self._hold_lease(db, lease),
            )
        return await project_span_batch(
            db,
            self._runtime,
            workspace,
            lease.claim,
            hold_lease=lambda: self._hold_lease(db, lease),
            max_spans=MAX_SPANS_PER_RUN,
        )

    @staticmethod
    async def _renew_for(db: AsyncSession, lease: _RunLease, seconds: int) -> bool:
        renewed = await renew_lease(db, lease.claim, lease_seconds=seconds)
        if type(renewed) is not ClaimedProjection:
            lease.lost = True
            return False
        lease.claim = renewed
        return True

    @staticmethod
    async def _hold_lease(db: AsyncSession, lease: _RunLease) -> bool:
        # Continuing after a lost claim would spend dependency calls on work another claim generation owns.
        remaining = (lease.claim.lease_until - utc_now()).total_seconds()
        if remaining > LEASE_RENEWAL_MARGIN_SECONDS:
            return True
        renewed = await renew_lease(db, lease.claim)
        if type(renewed) is not ClaimedProjection:
            lease.lost = True
            logger.warning(
                "Knowledge projection lease could not be renewed mid-run: workspace=%s", lease.claim.project_id
            )
            return False
        lease.claim = renewed
        return True


__all__ = [
    "GRAPH_RUN_TIMEOUT_SECONDS",
    "LEASE_RENEWAL_MARGIN_SECONDS",
    "MAX_SPANS_PER_RUN",
    "PROJECTION_RUN_TIMEOUT_SECONDS",
    "EvidenceProjector",
]
