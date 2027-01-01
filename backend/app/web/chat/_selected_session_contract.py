"""The ``selectedSession`` object: one shape for the bootstrap, the session view and the turn acknowledgement."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ...models import Project, User
from ...models import Session as AgentSession
from ...services.auth import create_session_stream_token
from ...services.run_capability.chat_write_plan import plan_view
from ...services.session.agent_selection_sources import (
    AGENT_SELECTION_SOURCE_METADATA_KEY,
    closed_agent_selection_source,
)
from ...services.session_contracts.titles import TITLE_SOURCE_KEY
from ...services.workflow_routing.proposal_decision import workflow_proposal_view
from ...time_utils import utc_isoformat
from ._session_labels import session_is_pinned, session_title

__all__ = ["SelectedRun", "build_selected_chat_session_contract", "session_metadata_fields"]


@dataclass(frozen=True, slots=True, kw_only=True)
class SelectedRun:
    status: str
    run_status: str
    completion_reason: str
    stop_reason: str | None
    task_run_id: str = ""
    task_status: str = ""
    task_error: str = ""


# What the payload says about the thread from its own metadata alone.
def session_metadata_fields(session: AgentSession, *, user: User, can_grant_standing: bool) -> dict[str, Any]:
    metadata = session.metadata_ or {}
    return {
        "titleSource": str(metadata.get(TITLE_SOURCE_KEY) or "") or None,  # a prompt's title gives way to a run's
        "agentSelectionSource": closed_agent_selection_source(metadata.get(AGENT_SELECTION_SOURCE_METADATA_KEY)),
        "workflowProposal": workflow_proposal_view(metadata),
        # A Workspace admin or owner may answer "Always for this Workspace"; the button is hidden
        # for everyone else (the server refuses a grant anyway).
        "canGrantStandingConfirmation": can_grant_standing,
        "routingIntent": str(metadata.get("routing_intent") or "").strip() or None,
        "routingReason": str(metadata.get("routing_reason") or "").strip() or None,
        "resumeState": str(metadata.get("resume_state") or "").strip() or None,
        # The request's confirmed write plan while it is active.
        "writePlan": plan_view(metadata),
        "startedAt": utc_isoformat(session.started_at),
        "streamToken": create_session_stream_token(user_id=user.id, session_id=session.id),
    }


def _row_fields(
    session: AgentSession, selected_row: dict[str, Any] | None, selected_project: Project | None
) -> dict[str, Any]:
    if selected_row:
        return {
            "threadNumber": int(selected_row.get("thread_number") or 0),
            "title": selected_row["title"],
            "projectName": selected_row["project_name"],
            "isPinned": bool(selected_row.get("is_pinned")),
        }
    return {
        "threadNumber": 0,
        "title": session_title(session, None),
        "projectName": selected_project.name if selected_project else "No project",
        "isPinned": session_is_pinned(session),
    }


def build_selected_chat_session_contract(
    *,
    selected_session: AgentSession | None,
    selected_row: dict[str, Any] | None,
    selected_project: Project | None,
    run: SelectedRun,
    selected_runtime_target_id: str,
    selected_runtime_label: str,
    selected_agent_id: str,
    selected_agent_name: str,
    selected_approvals: list[dict[str, Any]],
    user: User,
    can_grant_standing_confirmation: bool = False,
) -> dict[str, Any] | None:
    if selected_session is None:
        return None
    return {
        "id": selected_session.id,
        **_row_fields(selected_session, selected_row, selected_project),
        **session_metadata_fields(selected_session, user=user, can_grant_standing=can_grant_standing_confirmation),
        "status": run.status,
        "runStatus": run.run_status,
        "runCompletionReason": run.completion_reason,
        "stopReason": run.stop_reason,
        "projectId": selected_session.project_id,
        "runtimeTargetId": selected_runtime_target_id,
        "runtimeLabel": selected_runtime_label,
        "agentId": selected_agent_id,
        "agentName": selected_agent_name,
        "agentType": selected_session.agent_type or "diagnosis",
        # The workflow the thread's last turn was sent with (``turn_selection``); "" = standard, also for a
        # thread without a turn yet.
        "workflowKey": str((selected_session.metadata_ or {}).get("workflow_key") or "").strip(),
        "taskRunId": run.task_run_id,
        "taskStatus": run.task_status,
        "taskError": run.task_error,
        "approvalCount": len(selected_approvals),
        "pendingApprovalCount": sum(1 for approval in selected_approvals if approval.get("status") == "pending"),
    }
