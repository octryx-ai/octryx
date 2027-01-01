"""Read recorded profile identity and runtime outcomes independently of session snapshot assembly."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Literal

from .agent_reply_contract_schema import REASON_CONTRACT_INVALID, REASON_NOT_JSON, REASON_SCHEMA_MISMATCH

TURN_EXECUTION_SNAPSHOT_KEY = "turn_execution_snapshot"
TURN_EXECUTION_SNAPSHOT_VERSION = "turn_execution_snapshot.v1"
RUNTIME_OUTCOME_KEY = "runtime_outcome"
RUNTIME_OUTCOME_FINISHED = "finished"
RUNTIME_OUTCOME_STOPPED = "stopped"
RUNTIME_STOP_REASON_KEY = "runtime_stop_reason"
# Closed stop reasons: a final step that must use a tool declined after one reminder,
# or kept answering without its required tools until the step's attempt limit; or the
# answer-evidence guard withheld the final answer after its one reminder because it still
# cited none of the turn's sources, or cited a link no source of the turn carries.
RUNTIME_STOP_STEP_TOOL_REQUIRED = "step_tool_required"
RUNTIME_STOP_STEP_STALLED = "step_stalled"
RUNTIME_STOP_ANSWER_EVIDENCE_UNCITED = "answer_evidence_uncited"
RUNTIME_STOP_ANSWER_EVIDENCE_INVENTED_URL = "answer_evidence_invented_url"
# The agent's checked reply contract refused the final reply: one stop reason per
# closed validator code (``services/agent_reply_contract.check_reply``), same spelling.
RUNTIME_STOP_REPLY_CONTRACT_REASONS = frozenset({REASON_NOT_JSON, REASON_SCHEMA_MISMATCH, REASON_CONTRACT_INVALID})
RUNTIME_STOP_REASONS = frozenset(
    {
        RUNTIME_STOP_STEP_TOOL_REQUIRED,
        RUNTIME_STOP_STEP_STALLED,
        RUNTIME_STOP_ANSWER_EVIDENCE_UNCITED,
        RUNTIME_STOP_ANSWER_EVIDENCE_INVENTED_URL,
        *RUNTIME_STOP_REPLY_CONTRACT_REASONS,
    }
)
# Markers a runtime producer may write. ``failed`` is read from the trace's explicit
# ``raw_output.error`` marker instead; ``cancelled`` has no producer yet.
PRODUCED_RUNTIME_OUTCOMES = frozenset({RUNTIME_OUTCOME_FINISHED, RUNTIME_OUTCOME_STOPPED})

# Identifiers such as profile ids, workflow ids/keys, strategies, provider and model
# names. Whitespace, quotes, "=" and control characters are excluded so free text,
# key=value secrets, and headers cannot pass as a token.
_SAFE_TOKEN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:/@+\-]{0,159}$")

SnapshotReadStatus = Literal["ok", "missing", "malformed"]


@dataclass(frozen=True, slots=True)
class RecordedProfileIdentity:
    profile_id: str | None = None
    workflow_id: str | None = None
    workflow_key: str | None = None


def safe_token(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    candidate = value.strip()
    return candidate if _SAFE_TOKEN.fullmatch(candidate) else None


def recorded_turn_execution(context_snapshot: Any) -> tuple[SnapshotReadStatus, dict[str, Any] | None]:
    # The well-formed raw record; its values are not yet bounded.
    context = context_snapshot if isinstance(context_snapshot, dict) else {}
    raw = context.get(TURN_EXECUTION_SNAPSHOT_KEY)
    if raw is None:
        return "missing", None
    if not isinstance(raw, dict) or raw.get("version") != TURN_EXECUTION_SNAPSHOT_VERSION:
        return "malformed", None
    gate = raw.get("gate")
    if not isinstance(raw.get("execution_profile"), dict) or not isinstance(gate, dict):
        return "malformed", None
    return ("ok", raw) if isinstance(gate.get("allowed"), bool) else ("malformed", None)


def recorded_profile_identity(context_snapshot: Any) -> RecordedProfileIdentity:
    # The bounded profile identity; empty when the record is missing or malformed.
    _status, raw = recorded_turn_execution(context_snapshot)
    if raw is None:
        return RecordedProfileIdentity()
    profile = raw["execution_profile"]
    return RecordedProfileIdentity(
        profile_id=safe_token(profile.get("profile_id")),
        workflow_id=safe_token(profile.get("workflow_id")),
        workflow_key=safe_token(profile.get("workflow_key")),
    )


def runtime_outcome_section(raw: dict[str, Any]) -> dict[str, Any]:
    outcome = raw.get(RUNTIME_OUTCOME_KEY)
    stop_reason = raw.get(RUNTIME_STOP_REASON_KEY)
    if outcome == RUNTIME_OUTCOME_STOPPED and stop_reason not in RUNTIME_STOP_REASONS:
        outcome = None
    return {
        RUNTIME_OUTCOME_KEY: outcome if outcome in PRODUCED_RUNTIME_OUTCOMES else None,
        RUNTIME_STOP_REASON_KEY: stop_reason if outcome == RUNTIME_OUTCOME_STOPPED else None,
    }


def with_runtime_stop(context_snapshot: dict[str, Any], stop_reason: str) -> dict[str, Any]:
    copied = dict(context_snapshot or {})
    snapshot = copied.get(TURN_EXECUTION_SNAPSHOT_KEY)
    if stop_reason in RUNTIME_STOP_REASONS and isinstance(snapshot, dict):
        copied[TURN_EXECUTION_SNAPSHOT_KEY] = {
            **snapshot,
            RUNTIME_OUTCOME_KEY: RUNTIME_OUTCOME_STOPPED,
            RUNTIME_STOP_REASON_KEY: stop_reason,
        }
    return copied


__all__ = [
    "PRODUCED_RUNTIME_OUTCOMES",
    "RUNTIME_OUTCOME_FINISHED",
    "RUNTIME_OUTCOME_KEY",
    "RUNTIME_OUTCOME_STOPPED",
    "RUNTIME_STOP_ANSWER_EVIDENCE_INVENTED_URL",
    "RUNTIME_STOP_ANSWER_EVIDENCE_UNCITED",
    "RUNTIME_STOP_REASONS",
    "RUNTIME_STOP_REASON_KEY",
    "RUNTIME_STOP_REPLY_CONTRACT_REASONS",
    "RUNTIME_STOP_STEP_STALLED",
    "RUNTIME_STOP_STEP_TOOL_REQUIRED",
    "TURN_EXECUTION_SNAPSHOT_KEY",
    "TURN_EXECUTION_SNAPSHOT_VERSION",
    "RecordedProfileIdentity",
    "SnapshotReadStatus",
    "recorded_profile_identity",
    "recorded_turn_execution",
    "runtime_outcome_section",
    "safe_token",
    "with_runtime_stop",
]
