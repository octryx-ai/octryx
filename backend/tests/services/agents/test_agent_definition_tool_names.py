"""Publication checks tool names against the committed catalog, which names exactly the registered tools."""

from __future__ import annotations

from app.services.agent_definition_validation_steps import known_tool_names, validate_definition_steps
from app.tool_contracts.catalog import BUILT_IN_TOOL_NAMES
from app.tool_contracts.connector_ownership import SERVICE_ONLY_TOOLS
from app.tools.registry import TOOL_REGISTRY


def _codes(tool: str) -> list[str]:
    step = {"position": 1, "name": "Check", "step_type": "analysis", "step_config": {}, "allowed_tools": [tool]}
    return [issue.code for issue in validate_definition_steps([step])]


def test_the_catalog_names_exactly_the_registered_tools() -> None:
    assert frozenset(TOOL_REGISTRY) == BUILT_IN_TOOL_NAMES
    assert known_tool_names() == frozenset(TOOL_REGISTRY.keys() - SERVICE_ONLY_TOOLS)


def test_only_known_and_dynamic_tools_pass_and_a_service_only_tool_is_refused() -> None:
    assert _codes("knowledge_search") == [] and _codes("mcp__server__tool") == []
    assert _codes("no_such_tool") == ["unknown_tool"]
    assert SERVICE_ONLY_TOOLS and all(_codes(name) == ["unknown_tool"] for name in SERVICE_ONLY_TOOLS)
