"""Plugin metadata and REST write classes have one state, whichever path registers or reads them."""

from __future__ import annotations

from collections.abc import Iterator

import pytest

from app import tool_definitions as definitions
from app.tool_contracts.capability_requirements import CAPABILITY_CHANGE, CAPABILITY_READ_ONLY, tool_required_capability
from app.tool_contracts.catalog import BUILT_IN_TOOL_NAMES
from app.tool_contracts.metadata import ToolDefinitionMetadata, get_tool_definition_metadata
from app.tool_contracts.results import annotate_tool_result_payload
from app.tool_definitions import rest_tool_classes

_PLUGIN_TOOL = "contract_probe_plugin_tool"
_REST_TOOL = "rest__contract_probe__update"


@pytest.fixture(autouse=True)
def _clean_state() -> Iterator[None]:
    yield
    definitions.clear_plugin_tool_metadata()
    rest_tool_classes.forget_rest_tools()


def test_plugin_metadata_registered_on_the_former_path_is_read_by_the_contract() -> None:
    assert get_tool_definition_metadata(_PLUGIN_TOOL).risk == "unknown"
    definitions.register_plugin_tool_metadata(_PLUGIN_TOOL, ToolDefinitionMetadata(source="plugin", risk="read"))
    assert get_tool_definition_metadata(_PLUGIN_TOOL).source == "plugin"
    assert tool_required_capability(_PLUGIN_TOOL) == CAPABILITY_READ_ONLY


def test_a_rest_write_remembered_on_the_former_path_raises_the_contract_requirement() -> None:
    assert tool_required_capability(_REST_TOOL) == CAPABILITY_READ_ONLY
    rest_tool_classes.remember_rest_tool(_REST_TOOL, "change")
    assert tool_required_capability(_REST_TOOL) == CAPABILITY_CHANGE
    owner = annotate_tool_result_payload(_REST_TOOL, {"error": "refused"})["tool_execution"]["owner"]
    assert (owner["owner_type"], owner["risk"]) == ("dynamic_rest", "write")


def test_an_error_result_is_redacted() -> None:
    payload = annotate_tool_result_payload("bash", {"error": "clone https://bot:hunter2@git.example.test failed"})
    assert "hunter2" not in str(payload)


def test_the_assembled_definitions_are_the_catalog() -> None:
    assert set(definitions.get_all_definitions()) == BUILT_IN_TOOL_NAMES


def test_a_definition_missing_from_the_catalog_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(definitions, "DEFINITION_GETTERS", (lambda: {_PLUGIN_TOOL: {"type": "function"}},))
    with pytest.raises(ValueError, match=f"not in the contract catalog: {_PLUGIN_TOOL}"):
        definitions.get_all_definitions()
