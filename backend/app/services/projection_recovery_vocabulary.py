"""The resource type and the fixed operation and result tokens of a projection recovery and its audit record."""

from __future__ import annotations

RECOVERY_OPERATION_REQUEUE = "requeue_dead_letter"
RECOVERY_OPERATION_REQUEUE_ON_REUPLOAD = "requeue_dead_letter_on_reupload"
RECOVERY_OPERATION_RETRY_NOW = "retry_now"
REQUEUE_OPERATIONS = frozenset({RECOVERY_OPERATION_REQUEUE, RECOVERY_OPERATION_REQUEUE_ON_REUPLOAD})
ALL_RECOVERY_OPERATIONS = REQUEUE_OPERATIONS | {RECOVERY_OPERATION_RETRY_NOW}

RECOVERY_RESULT_REQUEUED = "requeued"
RECOVERY_RESULT_RETRY_SCHEDULED = "retry_scheduled"
RECOVERY_RESULT_ALREADY_PENDING = "already_pending"
RECOVERY_RESULT_ALREADY_DUE = "already_due"
RECOVERY_RESULT_NOT_RECOVERABLE = "not_recoverable"
# The two results that mean the row changed, and therefore that a record was written.
CHANGED_RESULTS = frozenset({RECOVERY_RESULT_REQUEUED, RECOVERY_RESULT_RETRY_SCHEDULED})
ALL_RECOVERY_RESULTS = CHANGED_RESULTS | {
    RECOVERY_RESULT_ALREADY_PENDING,
    RECOVERY_RESULT_ALREADY_DUE,
    RECOVERY_RESULT_NOT_RECOVERABLE,
}

# The audited resource is the durable obligation, not the document.
AUDIT_RESOURCE_TYPE = "knowledge_projection_outbox"
