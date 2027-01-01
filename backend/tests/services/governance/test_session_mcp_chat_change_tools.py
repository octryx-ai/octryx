"""The chat's own tools that need a change run, on the session MCP endpoint: found once and approved per call in a session
that may change; neither offered nor dispatched to one that only reads. The chat keeps them."""

from __future__ import annotations

import pytest

from app.services.mcp_registry_tools import served_definitions
from app.tool_contracts.capability_requirements import CAPABILITY_CHANGE, tool_required_capability
from app.tool_contracts.surfaces import CHAT_CHANGE_TOOLS, SESSION_CHANGE_TOOLS
from app.tools.registry import get_tool_definitions
from tests.mcp_native_support import mcp_request
from tests.scripted_pool_support import scripted_pool  # noqa: F401 - fixture
from tests.services.governance.test_session_mcp_change_tools import CREATE, _call, _run_world, _tool_check, _world

pytestmark = pytest.mark.asyncio
BUILD = "build_engineering_knowledge_pack"
SYNC = "run_design_trace_sync_workflow"
NAMES = sorted(CHAT_CHANGE_TOOLS)


async def _offers(world) -> list[str]:
    # A list, not a set: a tool offered twice shows up twice.
    answer, _ = await _call(world, "tool_search", {"query": "select:" + ",".join(NAMES)})
    return sorted(tool["name"] for tool in answer["tools"] if tool["name"] in CHAT_CHANGE_TOOLS)


async def _assert_locked(world) -> None:
    assert await _offers(world) == []
    listed = (await mcp_request(world.token, "tools/list", headers=world.headers))["result"]["tools"]
    assert not CHAT_CHANGE_TOOLS & {tool["name"] for tool in listed}
    for name in NAMES:
        for called, arguments in ((name, {}), ("tool_call", {"name": name, "arguments": {}})):
            refused, _ = await _call(world, called, arguments)
            assert refused.get("reason") == "tool_not_offered", (called, name, refused)


async def test_the_chat_keeps_both_tools_once_and_both_need_a_change_run():
    assert set(NAMES) == {BUILD, SYNC} and not CHAT_CHANGE_TOOLS & SESSION_CHANGE_TOOLS
    assert {tool_required_capability(name) for name in NAMES} == {CAPABILITY_CHANGE}
    for definitions in (get_tool_definitions(agent_type="diagnosis"),
                        served_definitions(change_tools=SESSION_CHANGE_TOOLS)):
        names = [tool["function"]["name"] for tool in definitions]
        assert [names.count(name) for name in NAMES] == [1, 1]


async def test_a_change_session_finds_each_tool_once_and_each_call_waits_for_approval(db, monkeypatch):
    world = await _world(db, monkeypatch, role="admin")
    assert await _offers(world) == NAMES
    listed = [tool["name"] for tool in
              (await mcp_request(world.token, "tools/list", headers=world.headers))["result"]["tools"]]
    assert [listed.count(name) for name in NAMES] == [1, 1], "loaded by the search, never twice"
    for name in NAMES:
        for called, arguments in ((name, {}), ("tool_call", {"name": name, "arguments": {}})):
            held, failed = await _call(world, called, arguments)
            assert failed and held.get("approval_required") is True and held["approval_id"], (called, name, held)


@pytest.mark.parametrize("mode, role, config", [
    ("plan", "admin", None),
    (None, "admin", None),
    ("default", "viewer", None),
    ("default", "admin", {"agent_gateway_policy": {"free_sessions": "read_only"}}),
    ("default", "admin", {"tool_policy": {"mode": "read_only"}}),
    ("default", "admin", {"tool_policy": {"mode": "read_only", "denylist": ["web_search"]}}),
    ("default", "admin", {"tool_policy": {"denylist": NAMES}}),
], ids=["plan", "unclassed", "viewer", "read-only-sessions", "read-only-project", "read-only-with-rules", "denied"])
async def test_a_session_that_only_reads_is_neither_offered_nor_dispatched(db, monkeypatch, mode, role, config):
    await _assert_locked(await _world(db, monkeypatch, mode=mode, role=role, config=config))


async def test_switching_to_plan_mode_locks_a_tool_the_session_already_loaded(db, monkeypatch):
    world = await _world(db, monkeypatch, role="admin")
    assert await _offers(world) == NAMES
    await _tool_check(world, "plan")
    await _assert_locked(world)


async def test_a_connection_without_a_launcher_session_is_not_a_change_run(db, monkeypatch):
    world = await _world(db, monkeypatch, role="admin")
    world.headers.pop("X-Octryx-Session")
    await _assert_locked(world)


@pytest.mark.usefixtures("scripted_pool")
@pytest.mark.parametrize("capability, allow", [("read_only", []), ("change", [CREATE])], ids=["reading", "one-draft"])
async def test_a_phase_that_does_not_open_the_change_tools_locks_both(db, monkeypatch, capability, allow):
    assert SESSION_CHANGE_TOOLS - set(allow)
    await _assert_locked(await _run_world(db, monkeypatch, capability=capability, allow=allow))
