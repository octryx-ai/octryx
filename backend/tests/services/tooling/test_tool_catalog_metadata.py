import pytest

from app.services.admin.connector.tool_catalog_entries import (
    connector_preset_tools,
    get_tool_catalog,
    resolve_connector_tools,
)
from app.tool_definitions.connectors import get_connectors_definitions


def test_tool_catalog_exposes_derived_metadata() -> None:
    entries = {entry["name"]: entry for entry in get_tool_catalog()}

    bash_entry = entries["bash"]
    assert bash_entry["default_connector"] == "system"
    assert bash_entry["enabled"] is True
    assert bash_entry["read_only"] is False
    assert bash_entry["concurrency_safe"] is False
    assert bash_entry["domain_label"] == "execution"
    assert bash_entry["source_label"] == "connector:system"

    mcp_entry = entries["list_mcp_servers"]
    assert mcp_entry["default_connector"] is None
    assert mcp_entry["enabled"] is True
    assert mcp_entry["read_only"] is True
    assert mcp_entry["concurrency_safe"] is True
    assert mcp_entry["domain_label"] == "mcp"
    assert mcp_entry["source_label"] == "mcp_bridge"

    github_entry = entries["list_github_action_runs"]
    assert github_entry["default_connector"] == "github"
    assert github_entry["enabled"] is True
    assert github_entry["domain_label"] == "github"
    assert github_entry["source_label"] == "connector:github"


@pytest.mark.parametrize("connector", ["aws", "azure", "gcp"])
def test_cloud_preset_tools_are_the_sorted_definitions_with_their_descriptions(connector: str) -> None:
    expected = [{"name": name, "description": definition["function"]["description"]}
                for name, definition in sorted(get_connectors_definitions().items()) if connector in name]
    assert expected and connector_preset_tools(connector) == expected


def test_a_policy_adds_registered_tools_and_removes_disabled_ones() -> None:
    offered = [tool["name"] for tool in resolve_connector_tools("azure")]
    changed = resolve_connector_tools(
        "azure", {"extra_tools": ["bash", "no_such_tool"], "disabled_tools": [offered[0]]})
    assert [tool["name"] for tool in changed] == [*offered[1:], "bash"]
    assert all(tool["description"] for tool in changed)
