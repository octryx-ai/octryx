"""Agent-visible definitions, including optional plugins, without loading the execution registry."""

from . import get_all_definitions, is_tool_definition_available_for_agent_type
from .connector_ownership import SERVICE_ONLY_TOOLS


def get_tool_definitions(agent_type: str = "change") -> list[dict]:
    definitions = get_all_definitions()

    return [
        definition
        for name, definition in definitions.items()
        if name not in SERVICE_ONLY_TOOLS and is_tool_definition_available_for_agent_type(name, agent_type)
    ]


def get_all_tools_with_plugins(agent_type: str = "diagnosis") -> list[dict]:
    base_tools = get_tool_definitions(agent_type)

    plugin_tools: list[dict] = []
    try:
        from ..plugins.core.manager import get_plugin_tools, load_plugins

        load_plugins()
        plugin_tools = get_plugin_tools()
    except (ImportError, AttributeError, RuntimeError, ValueError, OSError):
        pass

    return base_tools + plugin_tools
