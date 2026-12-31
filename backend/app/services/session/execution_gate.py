"""The execution gate: a turn runs only when its persisted execution profile allows it."""

from __future__ import annotations

from typing import Any

from ..execution_gate_contract import (
    EXECUTION_PROFILE_STATUS_ALLOWED,
    EXECUTION_PROFILE_STATUS_DENIED,
    EXECUTION_PROFILE_STATUS_NEEDS_APPROVAL,
    EXECUTION_PROFILE_STATUS_NEEDS_CLARIFICATION,
    EXECUTION_PROFILE_STATUS_NEEDS_CONFIGURATION,
    GATE_SOURCE_UNKNOWN_STATUS,
    GATE_STATUS_NEEDS_CONFIRMATION,
    ExecutionGateDecision,
)
from ..workflow_selection.resolution_states import STATUS_NEEDS_CONFIRMATION, WORKFLOW_PROPOSAL_SOURCE

# Equal to ``execution_gate_contract`` (pinned by a unit test); spelled out because the chat
# client's contract test reads these literals from this file.
GATE_SOURCE_PROFILE = "execution_profile"
GATE_SOURCE_MISSING_PROFILE = "missing_profile"
GATE_SOURCE_WORKFLOW_PROPOSAL = "workflow_proposal"
_NEEDS_CONFIRMATION_MESSAGE = (
    "A workflow was suggested for this request. It runs as a workflow run and does not start without your "
    "confirmation. Nothing was executed. Start the suggested workflow or continue without a workflow."
)

_BLOCKED_STATUS_MESSAGES: dict[str, str] = {
    EXECUTION_PROFILE_STATUS_DENIED: (
        "This request was denied by execution policy and was not executed."
    ),
    EXECUTION_PROFILE_STATUS_NEEDS_APPROVAL: (
        "This request requires an approval before it can run. It was not executed. "
        "Resolve the pending approval and send the request again."
    ),
    EXECUTION_PROFILE_STATUS_NEEDS_CONFIGURATION: (
        "This request requires configuration before it can run. It was not executed. "
        "Complete the missing configuration and send the request again."
    ),
    EXECUTION_PROFILE_STATUS_NEEDS_CLARIFICATION: (
        "This request needs clarification before it can run. It was not executed. "
        "Please restate the request with the missing details."
    ),
}
# ``run_capability.declared.SOURCE_MISSING_DECLARATION`` (spelled out: no import cycle). The internal reason ("no
# profile origin ...") stays in the trace and the ``agent.run.blocked_by_execution_profile`` log; the person reads
# what to do.
_CAPABILITY_SOURCE_MISSING_DECLARATION = "missing_declaration"
_MISSING_ORIGIN_MESSAGE = (
    "This message was not run: Octryx could not tell how it was started, so nothing was executed. "
    "Send it again as a new message in this chat. If this keeps happening, ask your Workspace admin to look at it."
)


def _pending_workflow_proposal(profile: dict[str, Any]) -> bool:
    policy = profile.get("policy") if isinstance(profile.get("policy"), dict) else {}
    return policy.get("source") == WORKFLOW_PROPOSAL_SOURCE and policy.get("status") == STATUS_NEEDS_CONFIRMATION


def _missing_origin(profile: dict[str, Any]) -> bool:
    capability = profile.get("capability") if isinstance(profile.get("capability"), dict) else {}
    return capability.get("source") == _CAPABILITY_SOURCE_MISSING_DECLARATION


def evaluate_execution_gate(execution_profile: Any) -> ExecutionGateDecision:
    if execution_profile is None:
        return ExecutionGateDecision(
            allowed=False,
            status=EXECUTION_PROFILE_STATUS_DENIED,
            decision_source=GATE_SOURCE_MISSING_PROFILE,
            reason="No execution profile was recorded for this turn.",
            user_message=(
                "This request was not executed because no execution profile was "
                "recorded for the turn. Run preparation should always produce one; "
                "please send the request again and have an administrator review the "
                "session if this repeats."
            ),
        )
    profile = execution_profile if isinstance(execution_profile, dict) else {}
    status = str(profile.get("status") or "").strip().lower()
    profile_reason = str(profile.get("reason") or "").strip()

    if status == EXECUTION_PROFILE_STATUS_ALLOWED and _pending_workflow_proposal(profile):
        return ExecutionGateDecision(
            allowed=False,
            status=GATE_STATUS_NEEDS_CONFIRMATION,
            decision_source=GATE_SOURCE_WORKFLOW_PROPOSAL,
            reason="A proposed workflow is waiting for the user's confirmation.",
            user_message=_NEEDS_CONFIRMATION_MESSAGE,
        )
    if status == EXECUTION_PROFILE_STATUS_ALLOWED:
        return ExecutionGateDecision(
            allowed=True,
            status=status,
            decision_source=GATE_SOURCE_PROFILE,
            reason=profile_reason or "Execution profile allowed this turn.",
            user_message="",
        )

    blocked_message = _BLOCKED_STATUS_MESSAGES.get(status)
    if blocked_message is not None:
        user_message = blocked_message
        if _missing_origin(profile):
            user_message = _MISSING_ORIGIN_MESSAGE
        elif profile_reason:
            user_message = f"{blocked_message}\n\nReason: {profile_reason}"
        return ExecutionGateDecision(
            allowed=False,
            status=status,
            decision_source=GATE_SOURCE_PROFILE,
            reason=profile_reason or f"Execution profile status is '{status}'.",
            user_message=user_message,
        )

    return ExecutionGateDecision(
        allowed=False,
        status=status or "missing",
        decision_source=GATE_SOURCE_UNKNOWN_STATUS,
        reason=f"Execution profile status '{status or 'missing'}' is not a known state.",
        user_message=(
            "This request was not executed because its execution state could not be "
            "determined. Please send the request again; if this repeats, an "
            "administrator should review the session's execution profile."
        ),
    )


__all__ = ["evaluate_execution_gate"]
