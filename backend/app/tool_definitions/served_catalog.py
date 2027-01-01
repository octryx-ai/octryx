"""The registry definitions the session MCP endpoint may serve, before any person, role or session narrows them."""

from __future__ import annotations

from typing import Any

from app.tool_contracts.surfaces import SESSION_CHANGE_TOOLS, served_over_mcp

#: The agent type whose registry definitions the endpoint serves (the chat's default); a session that may change is
#: also served ``SESSION_CHANGE_TOOLS`` and keeps the chat's ``CHAT_CHANGE_TOOLS``, each decided by its own name.
AGENT_TYPE = "diagnosis"


def definition_name(definition: dict[str, Any]) -> str:
    return str((definition.get("function") or {}).get("name") or "")


def served_definitions(skip: frozenset[str] = frozenset(), *,
                       change_tools: frozenset[str] = frozenset()) -> list[dict[str, Any]]:
    from .catalog import get_all_tools_with_plugins, get_tool_definitions

    served = get_all_tools_with_plugins(agent_type=AGENT_TYPE)
    if change_tools:
        served = [*served, *(definition for definition in get_tool_definitions(agent_type="change")
                             if definition_name(definition) in change_tools & SESSION_CHANGE_TOOLS)]
    return [definition for definition in served
            if served_over_mcp(definition_name(definition)) and definition_name(definition) not in skip]


__all__ = ["AGENT_TYPE", "definition_name", "served_definitions"]
