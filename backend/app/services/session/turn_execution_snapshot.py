"""Bounded per-turn snapshot of the execution profile and the execution-gate decision."""

from __future__ import annotations

import re
from typing import Any

from app.services.agent_reply_contract_schema import KIND_JSON_OBJECT, STATUS_SATISFIED, STATUS_VIOLATED

from ..execution_gate_contract import (
    GATE_SOURCES,
    GATE_STATUSES,
    PROFILE_STATUSES,
    UNKNOWN_VALUE,
    ExecutionGateDecision,
    bounded_sequence,
)
from ..run_capability.classes import CAPABILITY_CLASSES
from ..turn_execution_contract import (
    PRODUCED_RUNTIME_OUTCOMES,
    RUNTIME_OUTCOME_FINISHED,
    RUNTIME_OUTCOME_KEY,
    RUNTIME_OUTCOME_STOPPED,
    RUNTIME_STOP_ANSWER_EVIDENCE_INVENTED_URL,
    RUNTIME_STOP_ANSWER_EVIDENCE_UNCITED,
    RUNTIME_STOP_REASON_KEY,
    RUNTIME_STOP_REASONS,
    RUNTIME_STOP_REPLY_CONTRACT_REASONS,
    RUNTIME_STOP_STEP_STALLED,
    RUNTIME_STOP_STEP_TOOL_REQUIRED,
    TURN_EXECUTION_SNAPSHOT_KEY,
    TURN_EXECUTION_SNAPSHOT_VERSION,
    recorded_turn_execution,
    runtime_outcome_section,
    safe_token,
    with_runtime_stop,
)
from ..workflow_routing.proposal_states import (
    PROPOSAL_CONFIDENCES,
    PROPOSAL_REASON_CODES,
    PROPOSAL_STATUSES,
    WORKFLOW_PROPOSAL_VERSION,
)
from ..workflow_selection.resolution_states import WORKFLOW_PROPOSAL_KEY
from ..workflow_selection.selection import ROUTING_RESOLUTION_KEY
from .agent_selection_sources import AGENT_SELECTION_SOURCE_METADATA_KEY, closed_agent_selection_source
from .turn_tool_surface_record import (
    TOOL_SURFACE_SET_METADATA_KEY,
    TOOL_SURFACE_SOURCE_METADATA_KEY,
    TOOL_SURFACE_SOURCES,
)

# The context-snapshot key of a checked final reply's result: exactly ``check_reply``'s closed dict.
AGENT_REPLY_CONTRACT_KEY = "agent_reply_contract"

_PROPOSAL_CONFIDENCE_VALUES = frozenset(PROPOSAL_CONFIDENCES)
CAPABILITY_CLASS_VALUES = frozenset(CAPABILITY_CLASSES)
_TOOL_SURFACE_SOURCE_VALUES = frozenset(TOOL_SURFACE_SOURCES)

# Human display names (agent names): letters, digits, and light punctuation only.
_SAFE_DISPLAY = re.compile(r"^[\w][\w .,:()/+&'\-]{0,119}$")


def safe_display_name(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    candidate = value.strip()
    return candidate if _SAFE_DISPLAY.fullmatch(candidate) else None


def closed_value(value: Any, allowed: frozenset[str]) -> str:
    candidate = value.strip().lower() if isinstance(value, str) else ""
    return candidate if candidate in allowed else UNKNOWN_VALUE


def _turn_section(raw: Any) -> dict[str, Any]:
    turn = raw if isinstance(raw, dict) else {}
    return {
        "user_message_id": safe_token(turn.get("user_message_id")),
        "sequence": bounded_sequence(turn.get("sequence")),
    }


def _explicit_workflow_key(session_metadata: dict[str, Any], workflow_id: str | None) -> str | None:
    # Only a resolution that matched the same workflow as this turn's profile may
    # name the workflow key; a stale or unrelated resolution contributes nothing.
    resolution = session_metadata.get(ROUTING_RESOLUTION_KEY)
    if not isinstance(resolution, dict) or workflow_id is None:
        return None
    if safe_token(resolution.get("workflow_id")) != workflow_id:
        return None
    return safe_token(resolution.get("workflow_key"))


def _capability_section(raw: Any) -> dict[str, Any]:
    # Closed projection of the profile's run capability (services/run_capability).
    capability = raw if isinstance(raw, dict) else {}
    return {
        "class": closed_value(capability.get("class"), CAPABILITY_CLASS_VALUES),
        "source": safe_token(capability.get("source")),
        "enforced": capability.get("enforced") is True,
        "escalated": capability.get("escalated") is True,
        "agent_type_ignored": capability.get("agent_type_ignored") is True,
    }


def _profile_section(profile: dict[str, Any], *, present: bool, workflow_key: str | None) -> dict[str, Any]:
    return {
        "present": present,
        "version": safe_token(profile.get("version")),
        "status": closed_value(profile.get("status"), PROFILE_STATUSES),
        "profile_id": safe_token(profile.get("profile_id")),
        "decision_source": safe_token(profile.get("decision_source")),
        "execution_strategy": safe_token(profile.get("execution_strategy")),
        "effective_agent_type": safe_token(profile.get("effective_agent_type")),
        "workflow_id": safe_token(profile.get("workflow_id")),
        "workflow_key": workflow_key,
        "capability": _capability_section(profile.get("capability")),
    }


def workflow_proposal_section(raw: Any) -> dict[str, Any] | None:
    # The model-written ``reason`` never enters the projection.
    if not isinstance(raw, dict):
        return None
    confidence = raw.get("confidence")
    change_capable = raw.get("change_capable")
    return {
        "status": closed_value(raw.get("status"), PROPOSAL_STATUSES),
        "reason_code": closed_value(raw.get("reason_code"), PROPOSAL_REASON_CODES),
        "proposal_id": safe_token(raw.get("proposal_id")),
        "workflow_key": safe_token(raw.get("workflow_key")),
        "workflow_title": safe_display_name(raw.get("workflow_title")),
        "confidence": closed_value(confidence, _PROPOSAL_CONFIDENCE_VALUES) if confidence is not None else None,
        "change_capable": change_capable if isinstance(change_capable, bool) else None,
        # A phased workflow's start (``workflow_routing.phased_start``): its card asks to start a run.
        "phased": raw.get("phased") is True,
    }


def _turn_workflow_proposal(session_metadata: dict[str, Any]) -> dict[str, Any] | None:
    resolution = session_metadata.get(ROUTING_RESOLUTION_KEY)
    record = resolution.get(WORKFLOW_PROPOSAL_KEY) if isinstance(resolution, dict) else None
    if not isinstance(record, dict) or record.get("version") != WORKFLOW_PROPOSAL_VERSION:
        return None
    return workflow_proposal_section(record)


def tool_surface_section(source: Any, surface_set: Any) -> dict[str, Any]:
    return {"source": closed_value(source, _TOOL_SURFACE_SOURCE_VALUES), "set": safe_token(surface_set)}


def build_turn_execution_snapshot(
    *,
    execution_profile: Any,
    gate: ExecutionGateDecision,
    session_metadata: dict[str, Any] | None,
    agent_definition: dict[str, Any] | None,
) -> dict[str, Any]:
    profile = execution_profile if isinstance(execution_profile, dict) else {}
    metadata = session_metadata if isinstance(session_metadata, dict) else {}
    agent = agent_definition if isinstance(agent_definition, dict) else {}
    return {
        "version": TURN_EXECUTION_SNAPSHOT_VERSION,
        "execution_profile": _profile_section(
            profile,
            present=isinstance(execution_profile, dict),
            workflow_key=_explicit_workflow_key(metadata, safe_token(profile.get("workflow_id"))),
        ),
        "gate": {
            "allowed": gate.allowed is True,
            "status": closed_value(gate.status, GATE_STATUSES),
            "decision_source": closed_value(gate.decision_source, GATE_SOURCES),
        },
        "agent": {
            "id": safe_token(agent.get("id")),
            "name": safe_display_name(agent.get("name")),
            "selection_source": closed_agent_selection_source(metadata.get(AGENT_SELECTION_SOURCE_METADATA_KEY)),
        },
        "turn": _turn_section({"user_message_id": metadata.get("current_turn_user_message_id")}),
        "workflow_proposal": _turn_workflow_proposal(metadata),
        "tool_surface": tool_surface_section(
            metadata.get(TOOL_SURFACE_SOURCE_METADATA_KEY), metadata.get(TOOL_SURFACE_SET_METADATA_KEY)
        ),
    }


def read_turn_execution_snapshot(context_snapshot: Any) -> tuple[str, dict[str, Any] | None]:
    status, raw = recorded_turn_execution(context_snapshot)
    if raw is None:
        return status, None
    profile, gate = raw["execution_profile"], raw["gate"]
    agent = raw.get("agent") if isinstance(raw.get("agent"), dict) else {}
    surface = raw.get("tool_surface") if isinstance(raw.get("tool_surface"), dict) else {}
    return status, {
        "version": TURN_EXECUTION_SNAPSHOT_VERSION,
        "execution_profile": _profile_section(
            profile, present=profile.get("present") is True, workflow_key=safe_token(profile.get("workflow_key"))
        ),
        "gate": {
            "allowed": gate["allowed"],
            "status": closed_value(gate.get("status"), GATE_STATUSES),
            "decision_source": closed_value(gate.get("decision_source"), GATE_SOURCES),
        },
        "agent": {
            "id": safe_token(agent.get("id")),
            "name": safe_display_name(agent.get("name")),
            "selection_source": closed_agent_selection_source(agent.get("selection_source")),
        },
        "turn": _turn_section(raw.get("turn")),
        "workflow_proposal": workflow_proposal_section(raw.get("workflow_proposal")),
        "tool_surface": tool_surface_section(surface.get("source"), surface.get("set")),
        **runtime_outcome_section(raw),
    }


def read_agent_reply_contract(context_snapshot: Any) -> dict[str, Any] | None:
    record = context_snapshot.get(AGENT_REPLY_CONTRACT_KEY) if isinstance(context_snapshot, dict) else None
    if not isinstance(record, dict) or set(record) != {"kind", "status", "reason"}:
        return None
    kind, status, reason = record["kind"], record["status"], record["reason"]
    if not isinstance(kind, str) or not isinstance(status, str) or not (reason is None or isinstance(reason, str)):
        return None
    turn = context_snapshot.get(TURN_EXECUTION_SNAPSHOT_KEY)
    marker = runtime_outcome_section(turn) if isinstance(turn, dict) else {}
    outcome, stop_reason = marker.get(RUNTIME_OUTCOME_KEY), marker.get(RUNTIME_STOP_REASON_KEY)
    if kind != KIND_JSON_OBJECT:
        return None
    if status == STATUS_SATISFIED and reason is None and outcome == RUNTIME_OUTCOME_FINISHED:
        return {"kind": KIND_JSON_OBJECT, "status": STATUS_SATISFIED, "reason": None}
    if (
        status == STATUS_VIOLATED
        and reason in RUNTIME_STOP_REPLY_CONTRACT_REASONS
        and outcome == RUNTIME_OUTCOME_STOPPED
        and stop_reason == reason
    ):
        return {"kind": KIND_JSON_OBJECT, "status": STATUS_VIOLATED, "reason": reason}
    return None


__all__ = [
    "AGENT_REPLY_CONTRACT_KEY",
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
    "build_turn_execution_snapshot",
    "closed_value",
    "read_agent_reply_contract",
    "read_turn_execution_snapshot",
    "safe_display_name",
    "safe_token",
    "tool_surface_section",
    "with_runtime_stop",
    "workflow_proposal_section",
]
