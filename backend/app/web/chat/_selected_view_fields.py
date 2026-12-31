"""The selected-session part of a chat payload, shared by the bootstrap and the selected-session view. One builder, so a
switch through the view returns exactly the bootstrap's fields."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ...models import Project, ThreadContext, User
from ...models import Session as AgentSession
from ...services.session.chat_agent_guidance import CHAT_AGENT_GUIDANCE_KEY, project_chat_agent_guidance
from ...services.session.turn_tasks import effective_session_status
from ...services.standing_approvals.permission import can_grant_standing_approval
from ...services.workflow_runs.pr_links import session_pull_requests
from ...time_utils import utc_isoformat
from ._runtime_selection import ChatRuntimeSelection
from ._selected_session import SelectedChatSessionState, SelectedThreadRows, load_selected_chat_session_state
from ._selected_session_contract import build_selected_chat_session_contract
from ._selection_state import build_chat_selection_state
from ._thread_stats_payload import serialize_thread_stats

__all__ = ["SELECTED_VIEW_KEYS", "build_selected_view_fields"]

# The keys this module owns in the bootstrap payload (and the whole selected-session view payload).
SELECTED_VIEW_KEYS = (
    "requestedSessionNotFound",
    "selectedSession",
    "selectedSessionIsArchived",
    "selectedSessionIsRunning",
    "selectedMessages",
    "selectedMessagesHasMore",
    "selectedProject",
    "selectedProjectId",
    "runtimeOptions",
    "selectedRuntimeTargetId",
    "selectedRuntimeLabel",
    "selectedThinkingLevel",
    "selectedAgentId",
    "selectedAgentName",
    "selectedAgentType",
    "selectedAgentSelectionSource",
    "traceEvents",
    "traceEventCount",
    "selectedThreadStats",
    "selectedThreadContext",
    "selectedApprovals",
    "selectedSessionPullRequests",
    "selectedWorkspace",
    CHAT_AGENT_GUIDANCE_KEY,
)


def _serialize_thread_context(thread_context: ThreadContext | None) -> dict[str, Any] | None:
    if not thread_context:
        return None
    return {
        "id": thread_context.id,
        "version": int(thread_context.version or 0),
        "context": thread_context.context_json if isinstance(thread_context.context_json, dict) else {},
        "derivedFromMessageId": thread_context.derived_from_message_id or "",
        "updatedAt": utc_isoformat(thread_context.updated_at),
    }


async def _session_contract(
    db: AsyncSession,
    *,
    user: User,
    session: AgentSession | None,
    project: Project | None,
    selection: ChatRuntimeSelection,
    threads: SelectedThreadRows,
    state: SelectedChatSessionState,
) -> dict[str, Any] | None:
    return build_selected_chat_session_contract(
        selected_session=session,
        selected_row=threads.selected_row,
        selected_project=project,
        run=state.run,
        selected_runtime_target_id=selection.selected_runtime_target_id,
        selected_runtime_label=selection.selected_runtime_label,
        selected_agent_id=selection.selected_agent_id,
        selected_agent_name=selection.selected_agent.name if selection.selected_agent else "",
        selected_approvals=state.approvals,
        user=user,
        can_grant_standing_confirmation=await can_grant_standing_approval(
            db, user_id=user.id, project_id=session.project_id if session else None
        ),
    )


def _composer_fields(
    session: AgentSession | None, project: Project | None, selection: ChatRuntimeSelection
) -> dict[str, Any]:
    agent = build_chat_selection_state(
        selected_session_metadata=(session.metadata_ or {}) if session else None,
        selected_agent_id=selection.selected_agent_id,
        selected_agent=selection.selected_agent,
        selected_agent_type=selection.selected_agent_type,
        selected_agent_type_explicit=selection.selected_agent_type_explicit,
    )
    return {
        "selectedProject": {"id": project.id, "name": project.name} if project else None,
        "selectedProjectId": selection.selected_project_id,
        "runtimeOptions": selection.runtime_options,
        "selectedRuntimeTargetId": selection.selected_runtime_target_id,
        "selectedRuntimeLabel": selection.selected_runtime_label,
        "selectedThinkingLevel": selection.selected_thinking_level,
        "selectedAgentId": agent.selected_agent_id,
        "selectedAgentName": agent.selected_agent_name,
        "selectedAgentType": agent.selected_agent_type,
        "selectedAgentSelectionSource": agent.selected_agent_selection_source,
    }


async def build_selected_view_fields(
    db: AsyncSession,
    *,
    user: User,
    selected_session: AgentSession | None,
    selection: ChatRuntimeSelection,
    threads: SelectedThreadRows,
    requested_session_missing: bool,
    requested_agent_id: str = "",
) -> dict[str, Any]:
    project = await db.get(Project, selection.selected_project_id) if selection.selected_project_id else None
    state = SelectedChatSessionState()
    if selected_session:
        state = await load_selected_chat_session_state(
            db,
            user=user,
            session=selected_session,
            selected_runtime_label=selection.selected_runtime_label,
            threads=threads,
        )
    status = effective_session_status(selected_session) if selected_session else ""
    return {
        "requestedSessionNotFound": requested_session_missing,
        "selectedSession": await _session_contract(
            db,
            user=user,
            session=selected_session,
            project=project,
            selection=selection,
            threads=threads,
            state=state,
        ),
        "selectedSessionIsArchived": status == "archived",
        "selectedSessionIsRunning": status in {"running", "awaiting_subagents"},
        "selectedMessages": state.messages,
        "selectedMessagesHasMore": state.messages_has_more,
        **_composer_fields(selected_session, project, selection),
        "traceEvents": state.right_panel_events,
        "traceEventCount": len(state.right_panel_events),
        "selectedThreadStats": serialize_thread_stats(state.thread_stats),
        "selectedThreadContext": _serialize_thread_context(state.thread_context),
        "selectedApprovals": state.approvals,
        "selectedSessionPullRequests": await session_pull_requests(db, selected_session.id) if selected_session else [],
        "selectedWorkspace": None,
        CHAT_AGENT_GUIDANCE_KEY: await project_chat_agent_guidance(
            db, user_id=user.id, session=selected_session, requested_agent_id=requested_agent_id
        ),
    }
