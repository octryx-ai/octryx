"""The MCP dispatch contracts: grant scopes and the run-tool port come from neutral owners, wired by the endpoint."""

from __future__ import annotations

import pytest

from app.services.mcp_extra_tools import EXTRA_HANDLER_MCP_TOOLS
from app.services.mcp_parity_dispatch import PARITY_MCP_TOOLS
from app.services.mcp_registry_tools import required_scope
from app.services.mcp_workflow_run_tools import PHASE_OUTPUT_MCP_HANDLERS
from app.tool_contracts.mcp_grant_scopes import (
    PHASE_OUTPUT_TOOLS,
    PLATFORM_TOOL_SCOPES,
    RUN_TOOL_SCOPES,
    is_run_tool,
)
from app.tools.context import ToolContext
from app.tools.session_platform_tools import RUN_TOOLS_MISSING, SESSION_RUN_READ_TOOLS
from tests.guards._import_graph import app_sources, index_sources
from tests.guards.module_boundaries import BASELINE, graph_debt, python_edges

REMOVED = {
    "app.tools": (
        "mcp_agent_board_tools", "mcp_agent_presence_tools", "mcp_entity_graph_tools", "mcp_governed_knowledge",
        "mcp_parity_dispatch", "mcp_platform_tools", "mcp_secure_work_tools", "mcp_work_claim_tools",
        "mcp_work_handoff_tools",
    ),
    "app.services.mcp_parity_dispatch": ("mcp_governed_knowledge",),
    "app.services.mcp_registry_tools": ("mcp_parity_dispatch", "mcp_platform_tools"),
}
OWNERS = (
    "app.tools", "app.services.mcp_parity_dispatch", "app.services.mcp_registry_tools",
    "app.services.agent_board", "app.services.agent_presence", "app.services.secure_work",
    "app.services.knowledge_retrieval", "app.services.workspace_access", "app.services.own_task_reads",
    "app.services.approval", "app.services.exec_policy", "app.services.mcp_caller_workspace",
    "app.services.mcp_result_content",
)


@pytest.fixture(scope="module")
def graph():
    return python_edges(index_sources(app_sources()))[0]


def test_the_contract_names_exactly_the_dispatched_run_tools():
    assert set(RUN_TOOL_SCOPES) == set(PARITY_MCP_TOOLS) - set(EXTRA_HANDLER_MCP_TOOLS)
    assert PHASE_OUTPUT_TOOLS == set(PHASE_OUTPUT_MCP_HANDLERS)


@pytest.mark.parametrize("name", sorted(PARITY_MCP_TOOLS))
def test_the_endpoint_asks_for_the_scope_the_dispatcher_enforces(name):
    scope = PARITY_MCP_TOOLS[name][1]
    assert required_scope(name) == scope
    assert is_run_tool(name) is scope.startswith("workflow:")


@pytest.mark.parametrize("name", sorted(PLATFORM_TOOL_SCOPES))
def test_the_endpoint_asks_for_the_platform_tools_own_scope(name):
    assert required_scope(name) == PLATFORM_TOOL_SCOPES[name]


def test_another_tool_is_no_run_tool():
    assert not is_run_tool("knowledge_search") and not is_run_tool("")


@pytest.mark.asyncio
async def test_a_surface_without_the_run_tool_port_says_so_instead_of_running():
    status = next(tool for tool in SESSION_RUN_READ_TOOLS if tool.name == "workflow_run_status")
    context = ToolContext(user_id="u", project_ids=["w"], roles=[], session_id="s", project_config={}, db=object())
    answer = await status().execute({}, context)
    assert answer == RUN_TOOLS_MISSING and answer["state"] == "needs_configuration"


def test_the_decoupled_packages_do_not_load_each_other(graph):
    left = [(source, target) for source, targets in REMOVED.items() for target in targets
            if f"app.services.{target}" in graph[source]]
    assert left == []
    assert "app.tools" not in graph["app.services.mcp_parity_dispatch"]


def test_the_owners_of_the_moved_actions_gained_no_cyclic_edge(graph):
    debt = graph_debt(graph)
    cyclic = {name for item in debt for name in item.removeprefix("cycle ").split(" -> ")}
    assert not cyclic & {"app.tool_contracts", "app.services.mcp_governed_caller", "app.services.agent_presence"}
    known = set(BASELINE.read_text(encoding="utf-8").splitlines())
    own = {f"python {item}" for item in debt if item.removeprefix("cycle ").split(" -> ")[0] in OWNERS}
    assert own - known == set()
