"""Assembled tool definitions from all domain modules; their names and metadata are ``app.tool_contracts``."""

from __future__ import annotations

from app.connector_registry import provider_paths

__path__ = [*__path__, *provider_paths(__name__)]

from ..tool_contracts.metadata import (
    ToolDefinitionMetadata,
    clear_plugin_tool_metadata,
    get_tool_definition_metadata,
    is_tool_definition_available_for_agent_type,
    register_plugin_tool_metadata,
)
from .classification import KNOWN_DEFINITION_NAMES
from .getters import DEFINITION_GETTERS


def get_all_definitions() -> dict[str, dict]:
    """Merge all domain definitions into one dict; connector tools get their routing parameters."""
    from ..services.named_connections.tool_params import with_connection_params

    result: dict[str, dict] = {}
    for getter in DEFINITION_GETTERS:
        definitions = getter()
        for name, definition in definitions.items():
            if name in result:
                raise ValueError(f"Duplicate tool definition: {name}")
            if name not in KNOWN_DEFINITION_NAMES:
                raise ValueError(
                    f"Tool definition not in the contract catalog: {name}. Update the catalog with: "
                    "backend/.venv/bin/python backend/scripts/generate_tool_catalog.py"
                )
            result[name] = definition
    return with_connection_params(result)


def get_core_tool_names(agent_type: str = "diagnosis") -> list[str]:
    """Return names of core tools for an agent type (always directly available)."""
    return [
        name
        for name in get_all_definitions()
        if is_tool_definition_available_for_agent_type(name, agent_type) and get_tool_definition_metadata(name).is_core
    ]


def get_discoverable_tool_names(agent_type: str = "diagnosis") -> list[str]:
    """Return names of discoverable (long-tail) tools for an agent type."""
    return [
        name
        for name in get_all_definitions()
        if is_tool_definition_available_for_agent_type(name, agent_type)
        and not get_tool_definition_metadata(name).is_core
    ]


__all__ = [
    "DEFINITION_GETTERS",
    "ToolDefinitionMetadata",
    "clear_plugin_tool_metadata",
    "get_all_definitions",
    "get_core_tool_names",
    "get_discoverable_tool_names",
    "get_tool_definition_metadata",
    "is_tool_definition_available_for_agent_type",
    "register_plugin_tool_metadata",
]
