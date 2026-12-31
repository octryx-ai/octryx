"""One phase, role and capability check for every registry tool on the session MCP endpoint: the listing, tool_search, a
direct call and tool_call agree, and a call that may run still waits for a person's approval."""

from __future__ import annotations

import pytest
from octryx_plugins.base import BasePlugin, PluginMetadata, PluginToolDefinition

from app.plugins.core import manager
from app.services.session_contracts.child_limits import CANCEL_TOOL, CHILD_TOOL
from app.tool_contracts import call_metadata
from app.tool_contracts.capability_requirements import CAPABILITY_READ_ONLY, tool_required_capability
from app.tool_contracts.metadata import clear_plugin_tool_metadata
from app.tools.registry import TOOL_REGISTRY
from tests.mcp_native_support import mcp_request
from tests.scripted_pool_support import scripted_pool  # noqa: F401 - fixture
from tests.services.governance.test_session_mcp_change_phases import _hook, _pin
from tests.services.governance.test_session_mcp_change_tools import _call, _found, _run_world, _tool_check, _world

pytestmark = pytest.mark.asyncio
SUMMARY = "knowledge_episode_summary"
PLUGIN_READ, PLUGIN_WRITE = "rights_probe_read", "rights_probe_write"
CALLS = {
    SUMMARY: {"summary": "Shipping fee rule agreed."},
    CHILD_TOOL: {"tasks": [{"title": "Map the order API", "prompt": "List every order endpoint."}]},
    CANCEL_TOOL: {},
}
NAMES = frozenset(CALLS)


@pytest.fixture(autouse=True)
def ran(monkeypatch) -> list[str]:
    # What reached a tool's own code: the check and the approval come before it.
    calls: list[str] = []

    def record(name: str):
        async def execute(params, context):
            calls.append(name)
            return {"state": "recorded"}
        return execute

    for name in NAMES:
        monkeypatch.setattr(TOOL_REGISTRY[name], "execute", record(name))
    return calls


@pytest.fixture
def plugin(monkeypatch, ran) -> str:
    class Probe(BasePlugin):
        metadata = PluginMetadata(id="rights_probe", name="Rights probe", version="1.0.0", description="Rights probe")

        def get_tools(self) -> list[PluginToolDefinition]:
            return [PluginToolDefinition(PLUGIN_READ, "Reads", {"type": "object"}, risk="read"),
                    PluginToolDefinition(PLUGIN_WRITE, "Writes", {"type": "object"}, risk="write")]

        async def execute(self, params, context):
            ran.append("plugin")
            return {"success": True}

    # Found by the real loader, which every listing and call runs again.
    monkeypatch.setattr(manager, "PLUGIN_INSTANCES", {})
    monkeypatch.setattr(manager, "discover_plugins", lambda: [Probe])
    monkeypatch.setattr(manager, "read_plugin_state", lambda _path: {})
    yield PLUGIN_WRITE
    clear_plugin_tool_metadata()


async def _listed(world) -> set[str]:
    answer = await mcp_request(world.token, "tools/list", headers=world.headers)
    return {tool["name"] for tool in answer["result"]["tools"]}


async def _assert_locked(world, names=NAMES) -> None:
    assert await _found(world, names) == set()
    assert not set(names) & await _listed(world)
    for name in sorted(names):
        arguments = CALLS.get(name, {})
        for called, sent in ((name, arguments), ("tool_call", {"name": name, "arguments": arguments})):
            refused, _ = await _call(world, called, sent)
            assert refused.get("reason") == "tool_not_offered", (called, name, refused)


async def _assert_each_call_waits(world, names=NAMES) -> None:
    assert await _found(world, names) == set(names)
    assert set(names) <= await _listed(world), "loaded by the search"
    for name in sorted(names):
        arguments = CALLS.get(name, {})
        for called, sent in ((name, arguments), ("tool_call", {"name": name, "arguments": arguments})):
            held, failed = await _call(world, called, sent)
            assert failed and held.get("approval_required") is True and held["approval_id"], (called, name, held)


async def test_the_three_platform_writes_need_more_than_a_reading_session():
    assert CAPABILITY_READ_ONLY not in {tool_required_capability(name) for name in NAMES}


async def test_a_change_session_finds_them_and_each_call_waits_for_approval(db, monkeypatch, plugin, ran):
    world = await _world(db, monkeypatch)
    await _assert_each_call_waits(world, {SUMMARY, CHILD_TOOL, plugin})
    assert ran == []
    # Cancelling the session's own children asks nobody (``tool_approval.write_kinds``), but still needs the class.
    assert await _found(world, {CANCEL_TOOL}) == {CANCEL_TOOL}
    done, failed = await _call(world, CANCEL_TOOL, {})
    assert not failed and done == {"state": "recorded"} and ran == [CANCEL_TOOL]


@pytest.mark.parametrize("mode, role, config", [
    ("plan", "member", None),
    (None, "member", None),
    ("default", "viewer", None),
    ("default", "member", {"agent_gateway_policy": {"free_sessions": "read_only"}}),
    ("default", "member", {"tool_policy": {"mode": "read_only"}}),
], ids=["plan", "unclassed", "viewer", "read-only-sessions", "read-only-project"])
async def test_a_session_that_only_reads_reaches_no_write(db, monkeypatch, plugin, ran, mode, role, config):
    world = await _world(db, monkeypatch, mode=mode, role=role, config=config)
    await _assert_locked(world, NAMES | {plugin})
    assert ran == []
    assert await _found(world, {PLUGIN_READ, "product_run_list"}) == {PLUGIN_READ, "product_run_list"}, "reads stay"


async def test_plan_mode_locks_what_the_session_already_loaded(db, monkeypatch):
    world = await _world(db, monkeypatch)
    assert await _found(world, NAMES) == NAMES
    await _tool_check(world, "plan")
    await _assert_locked(world)


async def test_a_client_without_a_session_reaches_no_platform_write(db, monkeypatch):
    world = await _world(db, monkeypatch)
    world.headers.pop("X-Octryx-Session")
    await _assert_locked(world)


@pytest.mark.usefixtures("scripted_pool")
async def test_a_change_phase_opens_only_the_tools_it_names(db, monkeypatch, plugin, ran):
    world = await _run_world(db, monkeypatch, capability="change", allow=[SUMMARY])
    await _assert_each_call_waits(world, {SUMMARY})
    await _assert_locked(world, {CHILD_TOOL, CANCEL_TOOL, plugin, "product_run_list"})
    assert ran == []


@pytest.mark.usefixtures("scripted_pool")
@pytest.mark.parametrize("policy", [
    {"allowlist": sorted(NAMES), "denylist": sorted(NAMES)},
    {"allowlist": sorted(NAMES), "deny_patterns": ["*_child_sessions", "knowledge_episode_*"]},
    {"allowlist": []},
], ids=["denied", "denied-by-pattern", "empty-allow"])
async def test_a_change_phase_that_denies_or_names_nothing_locks_them(db, monkeypatch, policy):
    world = await _run_world(db, monkeypatch, capability="change", allow=[SUMMARY])
    await _pin(world, tool_policy=policy)
    await _assert_locked(world)


@pytest.mark.usefixtures("scripted_pool")
async def test_a_reading_phase_locks_them_even_where_a_pinned_version_names_them(db, monkeypatch):
    world = await _run_world(db, monkeypatch, capability="read_only", allow=[])
    await _pin(world, tool_policy={"allowlist": ["knowledge_search", *sorted(NAMES)]})
    await _assert_locked(world)


@pytest.mark.usefixtures("scripted_pool")
async def test_a_paused_run_and_plan_mode_lock_the_phases_own_tool(db, monkeypatch):
    world = await _run_world(db, monkeypatch, capability="change", allow=[SUMMARY])
    assert await _found(world, NAMES) == {SUMMARY}
    await _hook(world, "plan")
    await _assert_locked(world)
    await _hook(world, "default")
    assert await _found(world, NAMES) == {SUMMARY}
    world.run.status = "paused"
    await db.commit()
    await _assert_locked(world)


@pytest.mark.usefixtures("scripted_pool")
async def test_a_phase_without_a_visible_specification_offers_only_the_runs_own_tools(db, monkeypatch):
    world = await _run_world(db, monkeypatch, capability="change", allow=[SUMMARY])
    await _pin(world, inputs=["spec"])
    await _assert_locked(world, NAMES | {"product_run_list", "knowledge_changes"})
    assert "workflow_run_status" in await _listed(world)


@pytest.mark.usefixtures("scripted_pool")
async def test_a_hand_written_registry_tool_is_refused_outside_the_phase_too(db, monkeypatch):
    world = await _run_world(db, monkeypatch, capability="read_only", allow=[])
    refused, _ = await _call(world, "work_item_context", {"work_item": "ACME-1"})
    assert refused.get("reason") == "tool_not_offered", refused
    status, _ = await _call(world, "workflow_run_status", {})
    assert status.get("reason") != "tool_not_offered", status


async def test_a_read_whose_arguments_make_it_write_is_judged_by_the_sessions_class(db, monkeypatch, plugin, ran):
    monkeypatch.setitem(call_metadata._WRITING_CALLS, PLUGIN_READ, lambda params: params.get("fix") is True)
    world = await _world(db, monkeypatch, mode="plan")
    for called, wrap in ((PLUGIN_READ, False), ("tool_call", True)):
        def sent(arguments, wrap=wrap):
            return {"name": PLUGIN_READ, "arguments": arguments} if wrap else arguments

        read, failed = await _call(world, called, sent({}))
        assert not failed and read["success"] is True, read
        refused, failed = await _call(world, called, sent({"fix": True}))
        assert failed and "approval_id" not in refused and "error" in refused, refused
    assert ran == ["plugin", "plugin"], "only the reads ran"
