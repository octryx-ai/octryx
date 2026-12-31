"""Each of the five change tools of the session MCP endpoint is decided by its own name in the phase's allow and deny:
the drafts never open the chat's change tools, nor the other way round, called directly or through ``tool_call``."""

from __future__ import annotations

import pytest

from app.tool_contracts.surfaces import CHAT_CHANGE_TOOLS, SESSION_CHANGE_TOOLS
from tests.mcp_native_support import mcp_request
from tests.scripted_pool_support import scripted_pool  # noqa: F401 - fixture
from tests.services.governance.test_session_mcp_change_phases import _pin
from tests.services.governance.test_session_mcp_change_tools import _call, _found, _run_world

pytestmark = [pytest.mark.asyncio, pytest.mark.usefixtures("scripted_pool")]
DRAFTS, CHAT = sorted(SESSION_CHANGE_TOOLS), sorted(CHAT_CHANGE_TOOLS)
TOOLS = [*DRAFTS, *CHAT]


async def _phase(db, monkeypatch, **tool_policy):
    world = await _run_world(db, monkeypatch, capability="change", allow=[], role="admin")
    await _pin(world, tool_policy=tool_policy)
    return world


async def _assert_exactly(world, allowed: set[str]) -> None:
    # Direct calls first: nothing was searched or loaded before them.
    for name in TOOLS:
        for called, arguments in ((name, {}), ("tool_call", {"name": name, "arguments": {}})):
            answer, failed = await _call(world, called, arguments)
            if name in allowed:
                assert failed and answer.get("approval_required") is True, (called, name, answer)
            else:
                assert answer.get("reason") == "tool_not_offered", (called, name, answer)
    assert await _found(world, set(TOOLS)) == allowed
    listed = (await mcp_request(world.token, "tools/list", headers=world.headers))["result"]["tools"]
    assert {tool["name"] for tool in listed} & set(TOOLS) == allowed


@pytest.mark.parametrize("name", TOOLS)
async def test_a_phase_that_allows_one_tool_opens_only_that_one(db, monkeypatch, name):
    await _assert_exactly(await _phase(db, monkeypatch, allowlist=["knowledge_search", name]), {name})


@pytest.mark.parametrize("name", TOOLS)
async def test_denying_one_tool_by_name_locks_only_that_one(db, monkeypatch, name):
    await _assert_exactly(await _phase(db, monkeypatch, allowlist=TOOLS, denylist=[name]), set(TOOLS) - {name})


@pytest.mark.parametrize("name", TOOLS)
async def test_denying_one_tool_by_pattern_locks_only_that_one(db, monkeypatch, name):
    world = await _phase(db, monkeypatch, allowlist=TOOLS, deny_patterns=["*" + name[3:]])
    await _assert_exactly(world, set(TOOLS) - {name})


@pytest.mark.parametrize("allowed", [DRAFTS, CHAT, []], ids=["drafts", "chat", "none"])
async def test_one_group_never_opens_the_other(db, monkeypatch, allowed):
    await _assert_exactly(await _phase(db, monkeypatch, allowlist=allowed), set(allowed))
