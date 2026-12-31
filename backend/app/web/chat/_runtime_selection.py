"""Agent, runtime and thinking selection for a chat payload (bootstrap and selected-session view)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ...models import AgentDefinition, User
from ...models import Session as AgentSession
from ...services.agent_mode import DEFAULT_AGENT_MODE_KEY, resolve_agent_mode
from ...services.agent_visibility import visible_agent_clause
from ...services.session.turn_runtime_selection import sticky_session_runtime_target_id
from ...services.workspace_composition import get_workspace_execution_view

__all__ = ["AUTOMATIC_RUNTIME_LABEL", "ChatRuntimeSelection", "resolve_chat_runtime_selection"]

AUTOMATIC_RUNTIME_LABEL = "Automatic fallback chain"
DEFAULT_THINKING_LEVEL = "light"


@dataclass(slots=True)
class ChatRuntimeSelection:
    selected_agent_id: str
    selected_agent: AgentDefinition | None
    selected_agent_type: str
    selected_agent_type_explicit: bool
    selected_project_id: str
    runtime_options: list[dict[str, Any]]
    selected_runtime_target_id: str
    selected_runtime_label: str
    selected_thinking_level: str


async def _visible_agent(db: AsyncSession, *, user: User, agent_id: str) -> AgentDefinition | None:
    if not agent_id:
        return None
    return (
        await db.execute(
            select(AgentDefinition)
            .where(AgentDefinition.id == agent_id, await visible_agent_clause(db, user.id))
            .options(selectinload(AgentDefinition.steps), selectinload(AgentDefinition.group))
        )
    ).scalar_one_or_none()


def _selected_project_id(
    project_id: str, selected_session: AgentSession | None, selected_agent: AgentDefinition | None
) -> str:
    if project_id:
        return project_id
    if selected_session and selected_session.project_id:
        return selected_session.project_id
    return (selected_agent.project_id or "") if selected_agent else ""


def _runtime_thinking_and_mode(
    *,
    chosen_session: AgentSession | None,
    selected_agent: AgentDefinition | None,
    runtime_target_id: str,
    requested_mode_key: str,
) -> tuple[str, str, str]:
    # The pill shows a model only when a person chose it: an agent pin or the Workspace default
    # is an implicit source the server resolves per turn; pre-filling it would send it back as an explicit choice.
    if chosen_session is not None:
        thinking_level = str((chosen_session.metadata_ or {}).get("thinking_level") or DEFAULT_THINKING_LEVEL)
        agent_type = str(chosen_session.agent_type or DEFAULT_AGENT_MODE_KEY)
        return sticky_session_runtime_target_id(chosen_session), thinking_level, agent_type
    target_id = str(runtime_target_id or "").strip()
    if selected_agent and selected_agent.thinking_level:
        agent_type = str(selected_agent.agent_type or requested_mode_key or DEFAULT_AGENT_MODE_KEY)
        return target_id, selected_agent.thinking_level, agent_type
    return target_id, DEFAULT_THINKING_LEVEL, requested_mode_key


async def _runtime_options_and_label(
    db: AsyncSession, *, project_id: str, target_id: str, chosen_session: AgentSession | None
) -> tuple[list[dict[str, Any]], str]:
    from ...services.runtime_options import list_chat_runtime_options

    execution_view = await get_workspace_execution_view(db, workspace_id=project_id) if project_id else None
    options = await list_chat_runtime_options(
        db, workspace_execution_view=execution_view, include_runtime_target_id=target_id
    )
    label_by_id = {option["value"]: option["label"] for option in options}
    fallback = label_by_id.get("", AUTOMATIC_RUNTIME_LABEL)
    if target_id and chosen_session is not None:
        fallback = str((chosen_session.metadata_ or {}).get("runtime_label") or "").strip() or fallback
    return options, label_by_id.get(target_id, fallback)


async def resolve_chat_runtime_selection(
    db: AsyncSession,
    *,
    user: User,
    selected_session: AgentSession | None,
    new_thread: bool = False,
    project_id: str = "",
    runtime_target_id: str = "",
    agent_id: str = "",
    agent_type: str = "",
) -> ChatRuntimeSelection:
    chosen_session = selected_session if selected_session and not new_thread else None
    requested_mode = await resolve_agent_mode(db, agent_type or DEFAULT_AGENT_MODE_KEY)
    if chosen_session is not None:
        agent_id = str((chosen_session.metadata_ or {}).get("agent_definition_id") or "")
    selected_agent = await _visible_agent(db, user=user, agent_id=agent_id)
    selected_project_id = _selected_project_id(project_id, selected_session, selected_agent)
    target_id, thinking_level, selected_agent_type = _runtime_thinking_and_mode(
        chosen_session=chosen_session,
        selected_agent=selected_agent,
        runtime_target_id=runtime_target_id,
        requested_mode_key=requested_mode.key,
    )
    runtime_options, runtime_label = await _runtime_options_and_label(
        db, project_id=selected_project_id, target_id=target_id, chosen_session=chosen_session
    )
    return ChatRuntimeSelection(
        selected_agent_id=agent_id,
        selected_agent=selected_agent,
        selected_agent_type=selected_agent_type,
        selected_agent_type_explicit=bool(str(agent_type or "").strip()),
        selected_project_id=selected_project_id,
        runtime_options=runtime_options,
        selected_runtime_target_id=target_id,
        selected_runtime_label=runtime_label,
        selected_thinking_level=thinking_level,
    )
