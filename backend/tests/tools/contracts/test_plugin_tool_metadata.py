"""Registering plugin tool metadata never shadows another tool."""

from __future__ import annotations

from collections.abc import Iterator

import pytest

from app.tool_contracts.metadata import (
    ToolDefinitionMetadata,
    clear_plugin_tool_metadata,
    get_tool_definition_metadata,
    register_plugin_tool_metadata,
)

_READ = ToolDefinitionMetadata(owner_type="plugin", source="plugin", required_config="plugin:one")
_OTHER = ToolDefinitionMetadata(owner_type="plugin", source="plugin", required_config="plugin:two")
_RESERVED = ("bash", "Bash", " bash ", "mcp__a__b", "rest__a__b", "database_tool_a", "run_flow_a")


@pytest.fixture(autouse=True)
def _clean_state() -> Iterator[None]:
    clear_plugin_tool_metadata()
    yield
    clear_plugin_tool_metadata()


@pytest.mark.parametrize("name", _RESERVED)
def test_a_reserved_name_is_refused_and_keeps_its_own_metadata(name: str) -> None:
    before = get_tool_definition_metadata(name)
    with pytest.raises(ValueError, match="reserved"):
        register_plugin_tool_metadata(name, _READ)
    assert get_tool_definition_metadata(name) == before


def test_registration_still_trims_ignores_blank_names_and_repeats() -> None:
    register_plugin_tool_metadata("  probe_tool ", _READ)
    register_plugin_tool_metadata("probe_tool", _READ)
    register_plugin_tool_metadata(" ", _READ)
    assert get_tool_definition_metadata("probe_tool") is _READ


@pytest.mark.parametrize("name", ["probe_tool", "Probe_Tool"])
def test_a_second_owner_of_a_name_is_refused(name: str) -> None:
    register_plugin_tool_metadata("probe_tool", _READ)
    with pytest.raises(ValueError, match="already registered"):
        register_plugin_tool_metadata(name, _OTHER)
    assert get_tool_definition_metadata("probe_tool") is _READ
