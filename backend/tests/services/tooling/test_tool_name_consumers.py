"""Callers that need only tool names read the contract catalog: same answers, no schema assembled."""

from __future__ import annotations

import importlib
from typing import Any

import pytest

from app import tool_definitions as definitions
from app.services.admin.connector.tool_catalog_entries import tool_definition_domains
from app.services.data_classification.tool_facts import tool_connector_family
from app.services.instructions.conflicts import named_tools
from app.services.mcp_knowledge_protocol import _outside_chat_visibility
from app.services.policy_engine.entity_listing import tool_items
from app.services.run_capability import chat_writes
from app.services.run_capability.definition_contract import _definition_tool_names
from app.services.system_config import constants
from app.tool_contracts.metadata import (
    ToolDefinitionMetadata,
    clear_plugin_tool_metadata,
    register_plugin_tool_metadata,
)
from app.tool_definitions.getters import DEFINITION_GETTERS

_PLUGIN_TOOL = "jira_probe_plugin_tool"
_DOMAIN_ALLOWLIST_MODULES = frozenset({
    "connectors", "jira", "bitbucket", "confluence", "grafana", "prometheus", "loki", "kubernetes", "mcp",
})


def _module_of(getter: Any) -> str:
    return getter.__module__.rpartition(".")[2]


@pytest.fixture
def _fresh_caches(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(constants, "_DEFAULT_DOMAIN_TOOL_ALLOWLISTS", None)
    chat_writes.chat_connector_write_tool_names.cache_clear()
    yield
    chat_writes.chat_connector_write_tool_names.cache_clear()


@pytest.fixture
def _no_schemas(monkeypatch: pytest.MonkeyPatch, _fresh_caches: None) -> None:
    def refuse() -> dict[str, dict]:
        raise AssertionError("a name lookup assembled the tool schemas")

    monkeypatch.setattr(definitions, "DEFINITION_GETTERS", (refuse,))
    for getter in DEFINITION_GETTERS:
        monkeypatch.setattr(importlib.import_module(getter.__module__), getter.__name__, refuse)


def test_domain_labels_are_the_modules_of_the_definitions() -> None:
    expected = {name: _module_of(getter) for getter in DEFINITION_GETTERS for name in getter()}
    assert tool_definition_domains() == expected


def test_domain_allowlists_hold_the_sorted_defined_names(_fresh_caches: None) -> None:
    names = {name for getter in DEFINITION_GETTERS if _module_of(getter) in _DOMAIN_ALLOWLIST_MODULES
             for name in getter()}
    expected = {domain: sorted(name for name in names if any(word in name for word in words))
                for domain, words in constants._DOMAIN_KEYWORDS.items()}
    actual = constants.get_domain_tool_allowlists()
    assert actual == expected
    assert list(actual) == list(expected)


def test_listed_tools_are_the_sorted_definitions() -> None:
    assert [item["name"] for item in tool_items(limit=10_000)] == sorted(definitions.get_all_definitions())


def test_kubernetes_family_covers_every_kubernetes_definition() -> None:
    getter = next(getter for getter in DEFINITION_GETTERS if _module_of(getter) == "kubernetes")
    assert {tool_connector_family(name) for name in getter()} == {"kubernetes"}


def test_name_lookups_do_not_assemble_schemas(_no_schemas: None) -> None:
    assert named_tools("Use read_workspace_file, then bash; never no_such_tool.") == ["bash", "read_workspace_file"]
    assert tool_items("get_pod_logs")[0]["connector_family"] == "kubernetes"
    writes = chat_writes.chat_connector_write_tool_names()
    assert "create_confluence_page" in writes and list(writes) == sorted(writes)
    policy = {"allow_patterns": ["memory_*"], "denylist": ["memory_remember"]}
    assert _definition_tool_names({}, policy) == ["memory_recall"]
    assert "search_jira_tickets" in constants.get_domain_tool_allowlists()["jira"]
    assert tool_definition_domains()["bash"] == "execution"


def test_dynamic_names_stay_outside_the_built_in_listings(_fresh_caches: None) -> None:
    register_plugin_tool_metadata(
        _PLUGIN_TOOL, ToolDefinitionMetadata(owner_type="connector", connector="jira", risk="write"))
    try:
        assert chat_writes.is_chat_connector_write_tool(_PLUGIN_TOOL)
        assert _PLUGIN_TOOL not in chat_writes.chat_connector_write_tool_names()
        assert named_tools(_PLUGIN_TOOL) == []
        assert tool_items(_PLUGIN_TOOL) == []
        assert _outside_chat_visibility([_PLUGIN_TOOL, "rest__probe__read", "mcp__probe__read"], {}) == frozenset()
    finally:
        clear_plugin_tool_metadata()
