"""The chat state a client gets right after it starts or continues a turn: the selected thread only."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import Message, Project, User
from ...models import Session as AgentSession
from ...services.agent_mode import DEFAULT_AGENT_MODE_KEY, list_agent_modes, serialize_agent_mode
from ...services.session.chat_agent_guidance import CHAT_AGENT_GUIDANCE_KEY, project_chat_agent_guidance
from ...services.session.turn_tasks import effective_session_status
from ...services.session_contracts.run_state import get_session_run_completion_reason, get_session_run_status
from ...services.session_workspace.workspace import resolve_session_workspace_root
from ...services.standing_approvals.permission import can_grant_standing_approval
from ...services.workspace_composition import get_workspace_execution_view
from ..branding.store import load_branding_config
from ._agent_catalog import list_chat_agent_catalog
from ._launch_surface import build_chat_launch_surface, load_user_role_names, serialize_current_user
from ._runtime_selection import AUTOMATIC_RUNTIME_LABEL
from ._selected_session_contract import session_metadata_fields
from ._session_labels import session_is_pinned, session_title
from .messages import load_chat_message_page
from .run_status import session_stop_reason

__all__ = ["build_chat_turn_ack_state"]


@dataclass(frozen=True, slots=True, kw_only=True)
class _AckSelection:
    project: Project | None
    runtime_target_id: str
    runtime_options: list[dict[str, Any]]
    runtime_label: str
    agent_id: str
    agent_name: str
    agent_type: str


async def _runtime_selection(
    db: AsyncSession, session: AgentSession, runtime_target_id: str
) -> tuple[str, list[dict[str, Any]], str]:
    from ...services.runtime_options import list_chat_runtime_options

    metadata = session.metadata_ or {}
    execution_view = (
        await get_workspace_execution_view(db, workspace_id=session.project_id) if session.project_id else None
    )
    target_id = str(metadata.get("runtime_target_id") or runtime_target_id or "").strip()
    options = await list_chat_runtime_options(
        db, workspace_execution_view=execution_view, include_runtime_target_id=target_id
    )
    label_by_id = {option["value"]: option["label"] for option in options}
    fallback = str(metadata.get("runtime_label") or "").strip() or label_by_id.get("", AUTOMATIC_RUNTIME_LABEL)
    return target_id, options, label_by_id.get(target_id, fallback)


async def _first_user_message(db: AsyncSession, session: AgentSession) -> Message | None:
    return (
        await db.execute(
            select(Message)
            .where(Message.session_id == session.id, Message.role == "user", Message.content.is_not(None))
            .order_by(Message.created_at.asc(), Message.id.asc())
            .limit(1)
        )
    ).scalar_one_or_none()


async def _selected_session(
    db: AsyncSession, *, user: User, session: AgentSession, selection: _AckSelection
) -> dict[str, Any]:
    metadata = session.metadata_ or {}
    can_grant = await can_grant_standing_approval(db, user_id=user.id, project_id=session.project_id)
    return {
        "id": session.id,
        "threadNumber": 0,
        "title": session_title(session, await _first_user_message(db, session)),
        **session_metadata_fields(session, user=user, can_grant_standing=can_grant),
        "status": effective_session_status(session),
        "runStatus": get_session_run_status(session),
        "runCompletionReason": get_session_run_completion_reason(session),
        "stopReason": session_stop_reason(session),
        "projectId": session.project_id,
        "projectName": selection.project.name if selection.project else "No project",
        "isPinned": session_is_pinned(session),
        "runtimeTargetId": selection.runtime_target_id,
        "runtimeLabel": selection.runtime_label,
        "agentId": selection.agent_id,
        "agentName": selection.agent_name,
        "agentType": selection.agent_type,
        "workflowKey": str(metadata["workflow_key"] or "").strip() if "workflow_key" in metadata else None,
        "taskRunId": "",
        "taskStatus": "",
        "taskError": "",
        "approvalCount": 0,
        "pendingApprovalCount": 0,
    }


def _composer_state(
    session: AgentSession, selection: _AckSelection, *, thinking_level: str, selection_source: str | None
) -> dict[str, Any]:
    project = selection.project
    stored_level = (session.metadata_ or {}).get("thinking_level")
    return {
        "selectedProject": {"id": project.id, "name": project.name} if project else None,
        "selectedProjectId": session.project_id or "",
        "runtimeOptions": selection.runtime_options,
        "selectedRuntimeTargetId": selection.runtime_target_id,
        "selectedRuntimeLabel": selection.runtime_label,
        "selectedThinkingLevel": str(stored_level or thinking_level or "light").strip() or "light",
        "selectedAgentId": selection.agent_id,
        "selectedAgentName": selection.agent_name,
        "selectedAgentType": selection.agent_type,
        "selectedAgentSelectionSource": selection_source or "",
    }


async def _shell_fields(
    db: AsyncSession, *, user: User, session: AgentSession, project: Project | None
) -> dict[str, Any]:
    projects = [{"id": project.id, "name": project.name}] if project else []
    user_roles = await load_user_role_names(db, user)
    agent_options, agent_groups = await list_chat_agent_catalog(db, user=user, project_id=session.project_id)
    return {
        "currentUser": serialize_current_user(user, user_roles=user_roles),
        "launchSurface": build_chat_launch_surface(user_roles=user_roles, project_options=projects),
        "branding": load_branding_config(),
        # Not included in an acknowledgement (null): the client keeps its list; [] would mean "no chats".
        "activeThreadGroups": None,
        "archivedThreadCount": None,
        "archivedThreads": None,
        "agentModes": [serialize_agent_mode(mode) for mode in list_agent_modes()],
        "projects": projects,
        "traceEvents": [],
        "traceEventCount": 0,
        "selectedThreadStats": None,
        "selectedThreadContext": None,
        "selectedApprovals": [],
        "newThread": False,
        "settingsUrl": "/admin/settings",
        "toolsUrl": "/admin/tools",
        "controlPlaneUrl": "/chat?area=admin&tab=providers",
        "dashboardUrl": "/chat",
        "agentOptions": agent_options,
        "agentGroups": agent_groups,
    }


async def build_chat_turn_ack_state(
    db: AsyncSession,
    *,
    user: User,
    session: AgentSession,
    runtime_target_id: str = "",
    thinking_level: str = "light",
    agent_id: str = "",
    agent_type: str = "",
) -> dict[str, Any]:
    target_id, runtime_options, runtime_label = await _runtime_selection(db, session, runtime_target_id)
    # One owner-scoped projection with the bootstrap: the current name, never a persisted foreign one.
    guidance = await project_chat_agent_guidance(db, user_id=user.id, session=session)
    turn_agent = guidance["lastTurnAgent"] or {}
    selected_agent_id = str((session.metadata_ or {}).get("agent_definition_id") or agent_id or "").strip()
    selection = _AckSelection(
        project=await db.get(Project, session.project_id) if session.project_id else None,
        runtime_target_id=target_id,
        runtime_options=runtime_options,
        runtime_label=runtime_label,
        agent_id=selected_agent_id,
        agent_name=(turn_agent.get("name") or "") if turn_agent.get("id") == selected_agent_id else "",
        agent_type=session.agent_type or agent_type or DEFAULT_AGENT_MODE_KEY,
    )
    messages, messages_has_more = await load_chat_message_page(
        db,
        session=session,
        user=user,
        workspace_root=await resolve_session_workspace_root(db, session, create=False),
        selected_runtime_label=runtime_label,
    )
    selected_session = await _selected_session(db, user=user, session=session, selection=selection)
    return {
        **await _shell_fields(db, user=user, session=session, project=selection.project),
        "selectedSession": selected_session,
        "selectedSessionIsArchived": False,
        "selectedSessionIsRunning": True,
        "selectedMessages": messages,
        "selectedMessagesHasMore": messages_has_more,
        **_composer_state(
            session,
            selection,
            thinking_level=thinking_level,
            selection_source=selected_session["agentSelectionSource"],
        ),
        CHAT_AGENT_GUIDANCE_KEY: guidance,
    }
