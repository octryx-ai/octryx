"""Custom REST operations of a real launcher session: a write is listed and dispatched only where the session's mode, role
and phase let it write, and still waits for a person's approval."""

from __future__ import annotations

import pytest

from app.services.mcp_rest_tools import run_rest_mcp_tool
from tests.egress_support import public_source_dns  # noqa: F401 - fixture
from tests.mcp_claude_code_parity_support import _caller
from tests.scripted_pool_support import scripted_pool  # noqa: F401 - fixture
from tests.services.governance.test_session_mcp_change_phases import _pin
from tests.services.governance.test_session_mcp_change_tools import _run_world, _world
from tests.services.rest_connector.rest_connector_writes_support import (  # noqa: F401
    CREATE,
    LIST,
    _setup,
    api,
    fresh_view,
    no_policy,
)

pytestmark = [pytest.mark.asyncio, pytest.mark.usefixtures("public_source_dns", "no_policy")]
WRITE = {"operation": CREATE, "arguments": {"body": {"title": "From my session"}}}


async def _mcp(world, tool: str, arguments: dict) -> dict:
    caller = _caller(world.member, world.workspace, session_key=world.key)
    result = await run_rest_mcp_tool(world.db, caller=caller, tool_name=tool, arguments=arguments)
    await world.db.commit()
    return result


async def _operations(world) -> set[str]:
    return {entry["operation"] for entry in (await _mcp(world, "rest_operations", {})).get("operations", [])}


async def _desk(world) -> None:
    await _setup(world.db, grants=[{"role": "viewer", "workspace_id": world.workspace}])
    await world.db.commit()


async def test_a_session_that_may_write_waits_for_approval(db, monkeypatch, api):  # noqa: F811
    world = await _world(db, monkeypatch)
    await _desk(world)
    held = await _mcp(world, "rest_call", WRITE) if CREATE in await _operations(world) else {}
    assert held.get("approval_required") is True and held["approval_id"], held
    assert api.requests == []


@pytest.mark.parametrize("mode, role, config", [
    ("plan", "member", None),
    (None, "member", None),
    ("default", "viewer", None),
    ("default", "member", {"tool_policy": {"mode": "read_only"}}),
], ids=["plan", "unclassed", "viewer", "read-only-project"])
async def test_a_reading_session_reads_and_never_writes(db, monkeypatch, api, mode, role, config):  # noqa: F811
    world = await _world(db, monkeypatch, mode=mode, role=role, config=config)
    await _desk(world)
    assert await _operations(world) == {LIST}
    assert (await _mcp(world, "rest_call", WRITE))["reason"] == "rest_operation_unknown"
    assert api.requests == []
    assert (await _mcp(world, "rest_call", {"operation": LIST, "arguments": {}}))["status_code"] == 200


@pytest.mark.usefixtures("scripted_pool")
async def test_a_phase_opens_the_operations_only_by_naming_the_two_tools(db, monkeypatch, api):  # noqa: F811
    world = await _run_world(db, monkeypatch, capability="change", allow=[])
    await _desk(world)
    for tool, arguments in (("rest_operations", {}), ("rest_call", WRITE)):
        assert (await _mcp(world, tool, arguments))["reason"] == "tool_not_offered"
    await _pin(world, tool_policy={"allowlist": ["rest_operations", "rest_call"]})
    assert await _operations(world) == {LIST}, "an external write needs the deliver class"
    assert (await _mcp(world, "rest_call", WRITE))["reason"] == "rest_operation_unknown"
    assert api.requests == []


@pytest.mark.usefixtures("scripted_pool")
@pytest.mark.parametrize("allowlist", [["rest_operations", "rest_call"], []], ids=["named", "no-allowlist"])
async def test_a_phases_deny_pattern_reaches_the_operation_behind_rest_call(db, monkeypatch, api, allowlist):  # noqa: F811
    world = await _run_world(db, monkeypatch, capability="change", allow=[])
    await _desk(world)
    await _pin(world, tool_policy={"allowlist": allowlist, "deny_patterns": ["rest__other__*"]})
    assert await _operations(world) == {LIST}, "a pattern for another connector takes nothing"
    await _pin(world, tool_policy={"allowlist": allowlist, "deny_patterns": [LIST.rsplit("__", 1)[0] + "__*"]})
    assert await _operations(world) == set()
    refused = await _mcp(world, "rest_call", {"operation": LIST, "arguments": {}})
    assert refused["reason"] == "rest_operation_unknown" and api.requests == []
