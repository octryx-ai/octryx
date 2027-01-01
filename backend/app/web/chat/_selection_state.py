"""The agent the composer shows as selected: the thread's own, an explicit choice, or the default."""

from dataclasses import dataclass

from ...models import AgentDefinition
from ...services.agent_mode import DEFAULT_AGENT_MODE_KEY
from ...services.session.agent_selection_sources import (
    AGENT_SELECTION_SOURCE_METADATA_KEY,
    closed_agent_selection_source,
)

__all__ = ["ChatSelectionState", "build_chat_selection_state"]


@dataclass(frozen=True)
class ChatSelectionState:
    selected_agent_id: str
    selected_agent_name: str
    selected_agent_type: str
    selected_agent_selection_source: str


def build_chat_selection_state(
    *,
    selected_session_metadata: dict | None,
    selected_agent_id: str,
    selected_agent: AgentDefinition | None,
    selected_agent_type: str,
    selected_agent_type_explicit: bool,
) -> ChatSelectionState:
    session_exists = selected_session_metadata is not None
    agent_id = str(selected_agent_id or "").strip()
    agent_shown = session_exists or bool(agent_id and selected_agent is not None)
    source = (selected_session_metadata or {}).get(AGENT_SELECTION_SOURCE_METADATA_KEY)
    return ChatSelectionState(
        selected_agent_id=agent_id if agent_shown else "",
        selected_agent_name=selected_agent.name if agent_shown and selected_agent else "",
        selected_agent_type=(
            str(selected_agent_type or DEFAULT_AGENT_MODE_KEY).strip()
            if agent_shown or selected_agent_type_explicit
            else DEFAULT_AGENT_MODE_KEY
        ),
        selected_agent_selection_source=(closed_agent_selection_source(source) or "") if session_exists else "",
    )
