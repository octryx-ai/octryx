"""The MCP board, scope, status and tool modules depend on small contracts, and what they composed before still runs."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.services import mcp_governed_dispatch
from app.services.mcp_artifact_tools import ARTIFACT_MCP_TOOLS
from app.services.mcp_board_tool_names import ACK_TOOL, POST_TOOL, READ_TOOL
from app.services.mcp_extra_scope import WorkspaceBoundTool
from app.services.mcp_governed_caller import McpCaller
from app.services.mcp_read_only_tools import require_read_only
from app.services.mcp_run_board import run_board_handlers, run_board_tool
from app.services.mcp_web_tools import WEB_MCP_TOOLS
from tests.guards._import_graph import app_sources, index_sources
from tests.guards.module_boundaries import BASELINE, graph_debt, python_edges

S = "app.services."
GONE = {
    (S + "mcp_access_policy", S + "knowledge"),
    (S + "mcp_run_board", S + "mcp_agent_board_tools"),
    ("app.tools", S + "mcp_agent_board_tools"),
    (S + "mcp_artifact_tools", S + "mcp_connector_tools"),
    (S + "mcp_capability_catalog", S + "mcp_governance"),
    (S + "mcp_capability_mirror_rows", S + "mcp_governance"),
    (S + "mcp_extra_scope", "app.tools"),
    (S + "mcp_governed_knowledge", S + "devices"),
    (S + "mcp_governed_knowledge", "app.tools"),
    (S + "mcp_work_status_tools", S + "mcp_governed_knowledge"),
}
# These modules still call what they compose, but nothing they reach leads back to them.
OUTSIDE_EVERY_CYCLE = {S + name for name in (
    "compliance_audit", "mcp_agent_board_tools", "mcp_artifact_tools", "mcp_board_tool_names",
    "mcp_capability_catalog", "mcp_capability_identity", "mcp_capability_mirror_rows", "mcp_connector_tools",
    "mcp_governed_dispatch", "mcp_governed_knowledge", "mcp_read_only_tools", "mcp_run_board", "mcp_web_tools",
)}
CHANGED = OUTSIDE_EVERY_CYCLE | {
    S + "agent_board", S + "mcp_extra_scope", S + "mcp_extra_tools", S + "mcp_work_status_tools",
}


def test_the_removed_edges_are_gone_and_no_new_cyclic_edge_replaces_them():
    graph, _private = python_edges(index_sources(app_sources()))
    assert sorted((source, target) for source, target in GONE if target in graph[source]) == []
    ends = {item: set(item.removeprefix("cycle ").split(" -> ")) for item in graph_debt(graph)}
    assert sorted(item for item, pair in ends.items() if pair & OUTSIDE_EVERY_CYCLE) == []
    known = set(BASELINE.read_text().splitlines())
    assert sorted(item for item, pair in ends.items() if pair & CHANGED and f"python {item}" not in known) == []


def test_only_a_tool_that_reads_passes_the_read_only_check():
    require_read_only("web_search")
    with pytest.raises(ValueError, match="MCP connector tools must be read-only: memory_remember"):
        require_read_only("memory_remember")


async def test_a_diagram_is_kept_for_the_turn_before_the_content_check(monkeypatch):
    steps: list[tuple] = []
    result = {"diagram_xml": "<x/>"}
    session = object()
    caller = McpCaller(user_id="u", grant_id="g", scopes=("knowledge:read",))

    async def chain(_db, *, execute, required_scope, **_call):
        assert required_scope == "knowledge:read"
        return await execute(SimpleNamespace(id="u"), "w", "s")

    async def allowed(_db, _workspace, _tool):
        return True

    async def execute(_tool, params, context):
        steps.append(("run", params, context.project_ids))
        return result

    async def gateway_of(_db, _caller, _user, _workspace):
        return session

    async def keep(_db, *, gateway, user, workspace, tool_name, result):
        steps.append(("keep", gateway, user.id, workspace, tool_name, result))

    async def checked(tool_name, value, workspace):
        steps.append(("check", tool_name, workspace))
        return {**value, "checked": True}

    for name, fake in {"run_mcp_tool_chain": chain, "_project_policy_allows": allowed, "calling_session": gateway_of,
                       "keep_turn_diagram": keep, "execute_with_capability_check": execute,
                       "mcp_result_checked": checked}.items():
        monkeypatch.setattr(mcp_governed_dispatch, name, fake)
    answer = await mcp_governed_dispatch.run_governed_mcp_tool(
        None, caller=caller, tool_name="create_diagram", arguments={"xml": "x"})
    assert answer == {**result, "checked": True}
    assert steps == [("run", {"xml": "x"}, ["w"]), ("keep", session, "u", "w", "create_diagram", result),
                     ("check", "create_diagram", "w")]


def test_a_run_bound_grant_reaches_a_board_tool_only_with_its_own_scope():
    names = (POST_TOOL, READ_TOOL, ACK_TOOL)
    assert names == ("board_post", "board_read", "board_ack")
    assert [run_board_tool(name, ("workflow:read",)) for name in names] == [False, True, False]
    assert [run_board_tool(name, ("workflow:execute",)) for name in names] == [True, False, True]
    assert not run_board_tool("work_item_get", ("workflow:read", "workflow:execute"))


async def test_a_run_bound_call_is_narrowed_to_the_run():
    seen: dict[str, dict] = {}

    def handler(name):
        async def run(_db, *, user, scope, arguments):
            seen[name] = arguments
            return {}
        return run

    class Database:
        async def get(self, _model, item_id):
            return SimpleNamespace(id=item_id, source_key="T-1")

    run = SimpleNamespace(project_id="own", work_item_id="item", ticket_key=None)
    handlers = run_board_handlers({name: handler(name) for name in (POST_TOOL, READ_TOOL, ACK_TOOL)}, lambda: run)
    for call in handlers.values():
        await call(Database(), user=None, scope=None, arguments={"project_id": "foreign"})
    assert seen == {
        POST_TOOL: {"project_id": "own", "work_item_id": "item"},
        READ_TOOL: {"project_id": "own", "work_item_id": "item"},
        ACK_TOOL: {"project_id": "own"},
    }


@pytest.mark.parametrize("authorized", [{"state": "not_found", "error": "no"}, SimpleNamespace(project_id="w")])
async def test_the_bound_tool_runs_only_after_the_given_check_allows_it(authorized):
    calls: list[tuple] = []

    class Tool:
        name = "tool"

        async def execute(self, params, context):
            calls.append((params, context))
            return {"state": "ok"}

    async def authorize(_params, _context):
        return authorized

    params, context = {"a": 1}, SimpleNamespace()
    result = await WorkspaceBoundTool(Tool(), authorize=authorize).execute(params, context)
    if isinstance(authorized, dict):
        assert result is authorized and calls == []
    else:
        assert result == {"state": "ok"} and calls == [(params, context)]


@pytest.mark.parametrize("tool", [*ARTIFACT_MCP_TOOLS.values(), *WEB_MCP_TOOLS.values()], ids=lambda tool: tool.name)
async def test_every_served_tool_keeps_the_fixed_refusal_without_a_workspace(tool):
    context = SimpleNamespace(db=object(), project_config={}, project_ids=[], user_id="u")
    assert await tool.execute({}, context) == {
        "error": "No Knowledge workspace is in scope for this session.", "state": "not_found",
    }
    context.db = None
    assert await tool.execute({}, context) == {"error": "No active database session", "state": "unavailable"}
