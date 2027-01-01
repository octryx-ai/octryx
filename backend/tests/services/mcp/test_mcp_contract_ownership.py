"""The small MCP contracts keep one value for every owner, and the four former back edges stay out of any cycle."""

from __future__ import annotations

from contextlib import asynccontextmanager

from app.services import (
    mcp_access_policy,
    mcp_audit_vocabulary,
    mcp_governed_caller,
    mcp_governed_knowledge,
    mcp_governed_knowledge_tools,
    work_item_scope,
)
from app.services.data_classification import effect_rules
from app.services.mcp_capability_contract import DiscoveredMcpTool, mcp_capability_contract
from app.services.mcp_governance import capability_policy
from app.services.secure_work import access
from tests.guards._import_graph import app_sources, index_sources
from tests.guards.module_boundaries import graph_debt, python_edges

REMOVED = {
    "app.services.mcp_work_access": "app.services.secure_work",
    "app.services.mcp_governed_knowledge_tools": "app.services.mcp_governed_knowledge",
    "app.services.mcp_audit_vocabulary": "app.services.mcp_access_policy",
    "app.services.mcp_capability_contract": "app.services.mcp_governance",
}
CONTRACTS = {
    "app.services.work_item_scope",
    "app.services.mcp_governed_caller",
    "app.services.mcp_denial_reasons",
    "app.services.mcp_capability_identity",
}


def test_the_removed_edges_are_gone_and_no_contract_is_in_a_cycle():
    graph, _private = python_edges(index_sources(app_sources()))
    for source, target in REMOVED.items():
        assert target not in graph[source]
    cyclic = {name for item in graph_debt(graph) for name in item.removeprefix("cycle ").split(" -> ")}
    assert not cyclic & (CONTRACTS | REMOVED.keys())


def test_every_access_denial_reason_has_its_audit_action():
    # The classification owner still names the reason itself; both must stay the one stored value.
    assert effect_rules.REASON_MCP_SERVER_OFF in mcp_access_policy.DENIAL_REASONS
    assert mcp_access_policy.DENIAL_REASONS == {
        "missing_server_name", "classification_mcp_server_off", "explicit_server_deactivation",
        "mcp_server_not_active_for_project",
    }
    for reason in mcp_access_policy.DENIAL_REASONS:
        assert mcp_audit_vocabulary.connect_blocked(reason) in mcp_audit_vocabulary.ALL_ACTIONS


def test_the_existing_import_paths_give_the_same_objects():
    assert mcp_governed_knowledge.McpCaller is mcp_governed_caller.McpCaller
    assert access.work_scope_project_ids is work_item_scope.work_scope_project_ids
    assert access.work_item_in_scope is work_item_scope.work_item_in_scope
    contract = mcp_capability_contract(server_name="Docs", tool=DiscoveredMcpTool("find", "", {}))
    assert contract["sourceEntityType"] == capability_policy.MCP_CAPABILITY_SOURCE_ENTITY_TYPE == "mcp_server_tool"
    assert capability_policy.mcp_capability_binding_key(" Docs ", "find") == "mcp-capability:docs:find"
    assert capability_policy.mcp_capability_subject_key(" Docs ", "find") == "mcp__docs__find"


async def test_the_code_impact_tool_runs_only_through_the_injected_chain(monkeypatch):
    commits: list[bool] = []
    calls: list[tuple[str, str, dict]] = []

    class Database:
        async def commit(self) -> None:
            commits.append(True)

    @asynccontextmanager
    async def session():
        yield Database()

    async def run_tool(db, *, caller, tool_name, arguments):
        calls.append((caller.user_id, tool_name, arguments))
        return {"state": "ok"}

    class Server:
        def __init__(self) -> None:
            self.handlers: dict = {}

        def tool(self, **_options):
            return lambda handler: self.handlers.setdefault(handler.__name__, handler)

    monkeypatch.setattr(mcp_governed_knowledge_tools, "async_session_factory", session)
    server = Server()
    mcp_governed_knowledge_tools.register_governed_knowledge_tools(
        server, lambda ctx: ("person", None, "grant", ("knowledge:read",)), run_tool=run_tool
    )
    result = await server.handlers["knowledge_code_impact"](product="spring-boot", to_version="4.0")
    assert result == {"state": "ok"}
    # Unset optional arguments stay absent.
    assert calls == [("person", "knowledge_code_impact", {"product": "spring-boot", "to_version": "4.0"})]
    assert commits == [True]
