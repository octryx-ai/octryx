"""The execution gate's decision and its closed vocabulary, readable without the session services that take it."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

from .trace_gate_outcome import gate_outcome_marker

# The status an execution profile carries and the gate decides on.
ExecutionProfileStatus = Literal[
    "allowed",
    "denied",
    "needs_approval",
    "needs_configuration",
    "needs_clarification",
]

EXECUTION_PROFILE_STATUS_ALLOWED: ExecutionProfileStatus = "allowed"
EXECUTION_PROFILE_STATUS_DENIED: ExecutionProfileStatus = "denied"
EXECUTION_PROFILE_STATUS_NEEDS_APPROVAL: ExecutionProfileStatus = "needs_approval"
EXECUTION_PROFILE_STATUS_NEEDS_CONFIGURATION: ExecutionProfileStatus = "needs_configuration"
EXECUTION_PROFILE_STATUS_NEEDS_CLARIFICATION: ExecutionProfileStatus = "needs_clarification"

GATE_SOURCE_PROFILE = "execution_profile"
GATE_SOURCE_MISSING_PROFILE = "missing_profile"
GATE_SOURCE_UNKNOWN_STATUS = "unknown_execution_profile_status"
GATE_SOURCE_WORKFLOW_PROPOSAL = "workflow_proposal"
GATE_STATUS_NEEDS_CONFIRMATION = "needs_confirmation"
# Turn-trace ``source``/gate id of a persisted execution-gate outcome.
EXECUTION_GATE_TRACE_SOURCE = "execution_gate"

# What a recorded value outside its closed set is read as.
UNKNOWN_VALUE = "unknown"
PROFILE_STATUSES = frozenset(
    {
        EXECUTION_PROFILE_STATUS_ALLOWED,
        EXECUTION_PROFILE_STATUS_DENIED,
        EXECUTION_PROFILE_STATUS_NEEDS_APPROVAL,
        EXECUTION_PROFILE_STATUS_NEEDS_CLARIFICATION,
        EXECUTION_PROFILE_STATUS_NEEDS_CONFIGURATION,
    }
)
GATE_STATUSES = PROFILE_STATUSES | {"missing", GATE_STATUS_NEEDS_CONFIRMATION}
GATE_SOURCES = frozenset(
    {GATE_SOURCE_PROFILE, GATE_SOURCE_MISSING_PROFILE, GATE_SOURCE_UNKNOWN_STATUS, GATE_SOURCE_WORKFLOW_PROPOSAL}
)
_MAX_SEQUENCE = 10**6


@dataclass(frozen=True, slots=True)
class ExecutionGateDecision:
    allowed: bool
    status: str
    decision_source: str
    reason: str
    user_message: str

    def to_metadata(self) -> dict[str, Any]:
        return {
            "allowed": self.allowed,
            "status": self.status,
            "decision_source": self.decision_source,
            "reason": self.reason,
        }

    def trace_output(self) -> dict[str, Any]:
        return {
            "source": EXECUTION_GATE_TRACE_SOURCE,
            "profile_status": self.status,
            "decision_source": self.decision_source,
            "reason": self.reason,
            **gate_outcome_marker(
                gate=EXECUTION_GATE_TRACE_SOURCE, label="execution gate", status=self.status, reason=self.reason
            ),
        }


def bounded_sequence(value: Any) -> int | None:
    # A recorded turn's message sequence.
    if isinstance(value, bool) or not isinstance(value, int) or value < 0 or value > _MAX_SEQUENCE:
        return None
    return value


__all__ = [
    "EXECUTION_GATE_TRACE_SOURCE",
    "EXECUTION_PROFILE_STATUS_ALLOWED",
    "EXECUTION_PROFILE_STATUS_DENIED",
    "EXECUTION_PROFILE_STATUS_NEEDS_APPROVAL",
    "EXECUTION_PROFILE_STATUS_NEEDS_CLARIFICATION",
    "EXECUTION_PROFILE_STATUS_NEEDS_CONFIGURATION",
    "GATE_SOURCES",
    "GATE_SOURCE_MISSING_PROFILE",
    "GATE_SOURCE_PROFILE",
    "GATE_SOURCE_UNKNOWN_STATUS",
    "GATE_SOURCE_WORKFLOW_PROPOSAL",
    "GATE_STATUSES",
    "GATE_STATUS_NEEDS_CONFIRMATION",
    "PROFILE_STATUSES",
    "UNKNOWN_VALUE",
    "ExecutionGateDecision",
    "ExecutionProfileStatus",
    "bounded_sequence",
]
