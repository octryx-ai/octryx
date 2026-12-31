"""The outcome of a recovery, its refusal classification and its audit fields, for ``recovery``."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from ....models.project.knowledge_evidence import OUTBOX_STATE_PENDING
from ...projection_recovery_vocabulary import (
    CHANGED_RESULTS,
    RECOVERY_RESULT_ALREADY_DUE,
    RECOVERY_RESULT_ALREADY_PENDING,
    RECOVERY_RESULT_NOT_RECOVERABLE,
    REQUEUE_OPERATIONS,
)
from ..ledger.errors import EvidenceLedgerContractError

# Bounds for the audited values. Identifiers are UUID strings and tokens come from the
# shared recovery vocabulary, so nothing wider or outside this charset is legitimate.
_MAX_AUDIT_VALUE_CHARS = 64
# Every identifier this service accepts or records lives in a ``String(36)`` column.
_MAX_ID_CHARS = 36
_MAX_ACTOR_ROLE_CHARS = 100
_ID_CHARS = frozenset("0123456789abcdefABCDEF-")


@dataclass(frozen=True, slots=True)
class ProjectionRecovery:
    entry_id: str
    revision_id: str
    operation: str
    previous_state: str
    result: str
    outbox_state: str

    @property
    def changed(self) -> bool:
        return self.result in CHANGED_RESULTS


@dataclass(frozen=True, slots=True)
class _Obligation:
    entry_id: str
    state: str
    next_attempt_at: datetime
    due: bool
    # An applied parse that converted only part of a document the source still serves.
    partial: bool = False


def _refused(obligation: _Obligation, revision_id: str, operation: str) -> ProjectionRecovery:
    if operation in REQUEUE_OPERATIONS:
        result = (
            RECOVERY_RESULT_ALREADY_PENDING
            if obligation.state == OUTBOX_STATE_PENDING
            else RECOVERY_RESULT_NOT_RECOVERABLE
        )
    elif obligation.state == OUTBOX_STATE_PENDING:
        result = RECOVERY_RESULT_ALREADY_DUE
    else:
        result = RECOVERY_RESULT_NOT_RECOVERABLE
    return ProjectionRecovery(
        entry_id=obligation.entry_id,
        revision_id=revision_id,
        operation=operation,
        previous_state=obligation.state,
        result=result,
        outbox_state=obligation.state,
    )


def _audit_details(recovery: ProjectionRecovery) -> dict[str, str]:
    details = {
        "operation": recovery.operation,
        "outbox_entry_id": recovery.entry_id,
        "revision_id": recovery.revision_id,
        "previous_state": recovery.previous_state,
        "result": recovery.result,
    }
    for key, value in details.items():
        if type(value) is not str or not 0 < len(value) <= _MAX_AUDIT_VALUE_CHARS:
            raise EvidenceLedgerContractError()
        if key.endswith("_id") and not set(value) <= _ID_CHARS:
            # Identifiers are UUID strings; anything else would be free text.
            raise EvidenceLedgerContractError()
    return details
