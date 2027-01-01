"""The Knowledge MCP offers, describes and runs only what an installed provider answers."""

from __future__ import annotations

import pytest

from tests.support.provider_install_support import named_providers, probe

_SURFACE = """
from app.services.mcp_connector_tools import CONNECTOR_MCP_TOOLS
from app.services.mcp_governed_dispatch import EXTRA_GOVERNED_MCP_TOOLS, GOVERNED_MCP_TOOLS
from app.services.mcp_infra_tools import ACCESS_RULES, NEVER_SERVED
from app.services.mcp_knowledge_descriptions import KNOWLEDGE_MCP_TOOL_NAMES, knowledge_mcp_descriptions
from app.services.mcp_knowledge_protocol import build_knowledge_mcp_server
from app.services.mcp_server_catalog import server_catalog
from app.services.mcp_session_surface import _search_tool
from app.services.prompt_catalog.mcp_descriptions import mcp_description_specs
from app.tool_definitions import get_all_definitions
built_in = {name: item["function"]["description"] for name, item in get_all_definitions().items()}
served = build_knowledge_mcp_server().code_tool_descriptions()
result = {
    "served": served, "contract": knowledge_mcp_descriptions(built_in), "names": sorted(KNOWLEDGE_MCP_TOOL_NAMES),
    "runners": sorted({*CONNECTOR_MCP_TOOLS, *GOVERNED_MCP_TOOLS, *EXTRA_GOVERNED_MCP_TOOLS}),
    "rules": sorted(ACCESS_RULES), "never": sorted(NEVER_SERVED), "presets": sorted(server_catalog()),
    "search": _search_tool("").description, "specs": [spec.seed for spec in mcp_description_specs()],
}
"""
_CLUSTER = {"list_k8s_pods", "get_k8s_events", "describe_k8s_node"}


@pytest.mark.parametrize("installed", [(), ("servicenow",), ("kubernetes",), ("jira", "github")])
def test_nothing_on_the_mcp_names_or_runs_an_absent_provider(installed):
    found = probe(_SURFACE, *installed)
    assert found["served"] == found["contract"] and sorted(found["served"]) == found["names"]
    for part, value in found.items():
        assert named_providers(value) <= set(installed), (part, named_providers(value) - set(installed))
    assert found["presets"] == ["context7"]
    assert found["rules"] == [key for key in ("kubernetes",) if key in installed]
    assert (_CLUSTER <= set(found["runners"])) is ("kubernetes" in installed)
    assert "AWS account" not in "".join(found["served"].values())
    assert {"work_item_find", "work_item_analysis_submit", "web_fetch"} <= set(found["served"]), "the platform's own tools stay"
    assert ("'pull requests'" in found["search"]) is ("github" in installed)
    assert "e.g. )" not in found["search"]


def test_the_full_install_keeps_every_text():
    found = probe(_SURFACE, full=True)
    served = found["served"]
    assert "(e.g. 'confluence page', 'pull requests')" in found["search"]
    assert served["work_item_find"].startswith("Find a work item by Jira source key or platform id")
    assert "(never synced to Jira or any tracker)" in served["work_item_create"]
    assert served["work_item_create"].endswith("Use for agent working tasks - Jira stays the human task list.")
    assert served["work_item_transition"].endswith("mapped Jira transitions execute as configured.")
    assert "knowledge_search, knowledge_read, work_item_context or a ServiceNow read tool of this session. Answers" in (
        served["work_item_analysis_submit"])
    assert served["list_k8s_pods"].endswith("; the cluster or AWS account is the Workspace's connector configuration.")
    assert found["presets"] == ["aws-knowledge", "context7"] and found["rules"] == ["aws", "kubernetes"]
    assert {"jira_release_status", "search_confluence", "get_servicenow_record", "aws_read_operation"} <= set(served)
    assert {"list_k8s_secrets", "aws_action_operation"} <= set(found["never"])
