"""A run phase's deny patterns hold on the HTTP tool endpoint (``POST /api/v1/mcp/knowledge/tools/{tool}``) as they do on
the session MCP endpoint, also where the phase lists no tools."""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import select, update

from app.models import AgentDefinition, AgentDefinitionRevision, AgentPresence
from app.services import mcp_seat_analysis_guard
from app.services.mcp_http_phase_deny import HANDLER_JUDGED_TOOLS
from app.services.mcp_knowledge_protocol import build_knowledge_mcp_server
from app.services.mcp_parity_dispatch import PARITY_MCP_TOOLS
from tests.mcp_native_support import session_factory
from tests.scripted_pool_support import scripted_pool  # noqa: F401 - fixture
from tests.services.governance.test_session_mcp_change_phases import _pin
from tests.services.governance.test_session_mcp_change_tools import _call, _run_world
from tests.test_agent_tools_deny_dispatch import _deny_for_engineer

pytestmark = [pytest.mark.asyncio, pytest.mark.usefixtures("scripted_pool")]
SEARCH, PAGE, STATUS = "search_confluence", "get_confluence_page", "workflow_run_status"
OUTPUT, TICKETS = "workflow_confirm", "search_jira_tickets"
ARGUMENTS = {TICKETS: {"jql": "project = SHOP"}, "get_jira_ticket": {"ticket_key": "SHOP-1"},
SEARCH: {"query": "shipping"}, PAGE: {"page_id": "1"}, OUTPUT: {"approval_id": "unknown"}}
DENIED = "tool_not_offered"


async def _post(client, world, name: str) -> dict:
    headers = {"Authorization": f"Bearer {world.token}", **world.headers}
    response = await client.post(f"/api/v1/mcp/knowledge/tools/{name}", headers=headers,
                                 json={"arguments": ARGUMENTS.get(name, {})})
    assert response.status_code == 200, response.text
    return response.json()["result"]


async def _phase(db, monkeypatch, **tool_policy):
    world = await _run_world(db, monkeypatch, capability="read_only", allow=[])
    await _pin(world, tool_policy=tool_policy)
    return world


async def test_a_deny_pattern_refuses_over_http_where_the_phase_lists_no_tools(client, db, monkeypatch):
    world = await _phase(db, monkeypatch, allowlist=[])
    assert (await _post(client, world, SEARCH)).get("reason") == "connector_not_configured", "reaches the tool"
    await _pin(world, tool_policy={"allowlist": [], "deny_patterns": ["search_confluence*"]})
    refused = await _post(client, world, SEARCH)
    assert refused.get("reason") == DENIED and "error" in refused, refused
    assert (await _post(client, world, PAGE)).get("reason") != DENIED, "only what the pattern matches"


@pytest.mark.parametrize("policy, denied", [
    ({"allowlist": [], "deny_patterns": ["*_confluence"]}, True),
    ({"allowlist": [], "deny_patterns": ["search_conf?uence"]}, True),
    ({"allowlist": [SEARCH], "deny_patterns": ["search_confluence*"]}, True),
    ({"allowlist": [], "denylist": [SEARCH]}, True),
    ({"allowlist": [], "deny_patterns": ["SEARCH_CONFLUENCE*"]}, False),
    ({"allowlist": [], "deny_patterns": ["confluence"]}, False),
], ids=["suffix", "single-character", "allowed-by-name", "exact-name", "other-case", "no-substring"])
async def test_http_and_session_mcp_read_a_pattern_the_same_way(client, db, monkeypatch, policy, denied):
    world = await _phase(db, monkeypatch, **policy)
    native, _ = await _call(world, SEARCH, ARGUMENTS[SEARCH])
    assert (native.get("reason") == DENIED) is denied, native
    assert ((await _post(client, world, SEARCH)).get("reason") == DENIED) is denied


async def test_the_tools_whose_handlers_judge_the_phase_are_those_the_mcp_server_registers_by_hand():
    own = build_knowledge_mcp_server().own_tool_names()
    assert HANDLER_JUDGED_TOOLS == {name for name in own if PARITY_MCP_TOOLS.get(name, (None, ""))[1].startswith(
        "workflow:")}


async def test_a_pattern_for_everything_reaches_the_same_run_tools_on_both_ways(client, db, monkeypatch):
    world = await _phase(db, monkeypatch, allowlist=[], deny_patterns=["*"])
    for name, denied in ((SEARCH, True), (STATUS, True), (OUTPUT, False)):
        native, _ = await _call(world, name, ARGUMENTS.get(name, {}))
        assert (native.get("reason") == DENIED) is denied, (name, native)
        assert ((await _post(client, world, name)).get("reason") == DENIED) is denied, name


async def _denied_on_both_ways(client, world, name: str) -> bool:
    native, _ = await _call(world, name, ARGUMENTS.get(name, {}))
    over_http = await _post(client, world, name)
    assert (native.get("reason") == DENIED) is (over_http.get("reason") == DENIED), (name, native, over_http)
    return over_http.get("reason") == DENIED


async def _without_a_runnable_agent(db) -> None:
    engineer = (await db.execute(select(AgentDefinition).where(AgentDefinition.builtin_key == "engineer"))).scalar_one()
    await db.execute(update(AgentDefinitionRevision).where(
        AgentDefinitionRevision.definition_id == engineer.id,
        AgentDefinitionRevision.status == "published").values(status="superseded"))
    await db.commit()


async def test_a_phase_that_names_its_tools_keeps_the_others_out_on_both_ways(client, db, monkeypatch):
    world = await _phase(db, monkeypatch, allowlist=[SEARCH])
    assert await _denied_on_both_ways(client, world, PAGE)
    assert await _denied_on_both_ways(client, world, "product_run_list"), "not only connector tools"
    assert not await _denied_on_both_ways(client, world, SEARCH)
    assert not await _denied_on_both_ways(client, world, STATUS), "the run's own tools stay"


@pytest.mark.parametrize("policy", [{"allowlist": []}, {"allowlist": [], "deny_patterns": ["search_confluence*"]},
                                    {"allowlist": [SEARCH]}], ids=["open", "pattern", "named"])
async def test_a_phase_without_a_runnable_agent_has_no_tools_on_both_ways(client, db, monkeypatch, policy):
    world = await _phase(db, monkeypatch, **policy)
    await _without_a_runnable_agent(db)
    assert await _denied_on_both_ways(client, world, SEARCH) and await _denied_on_both_ways(client, world, PAGE)
    assert not await _denied_on_both_ways(client, world, STATUS)


@pytest.mark.parametrize("runnable", [True, False], ids=["agent", "no-agent"])
@pytest.mark.parametrize("status", ["paused", "waiting"])
@pytest.mark.parametrize("deny", [{"deny_patterns": ["search_confluence*"]}, {"denylist": [SEARCH]}],
                         ids=["pattern", "exact-name"])
async def test_what_the_phase_denies_stays_denied_while_the_run_stands_still(client, db, monkeypatch, deny, status,
                                                                             runnable):
    world = await _phase(db, monkeypatch, allowlist=[], **deny)
    if not runnable:
        await _without_a_runnable_agent(db)
    world.run.status = status
    await db.commit()
    assert await _denied_on_both_ways(client, world, SEARCH)
    for name in (PAGE, STATUS, "workflow_decide"):
        assert not await _denied_on_both_ways(client, world, name), "it still reads, and a person can decide it"


async def _fail_phase(world, monkeypatch, failure: str) -> None:
    # As a launcher registers it: the session's presence, which the run's tools deny resolves the session by.
    monkeypatch.setattr(mcp_seat_analysis_guard, "async_session_factory", session_factory(world.db))
    world.db.add(AgentPresence(id=str(uuid.uuid4()), session_key=world.key, session_id=world.gateway.id,
                               user_id=world.member, project_id=world.workspace, profile="device",
                               client="octryx-claude", device_key="device-phase"))
    if failure in ("agent", "both"):
        await world.db.execute(update(AgentDefinition).where(AgentDefinition.builtin_key == "engineer").values(
            is_active=False))
    await world.db.commit()
    if failure in ("source", "both"):
        await _pin(world, inputs=["spec"])


async def _refused_on_both_ways(client, world, name: str) -> bool:
    native, _ = await _call(world, name, ARGUMENTS.get(name, {}))
    over_http = await _post(client, world, name)
    refused = [answer.get("reason") in {DENIED, "agent_tools_deny"} for answer in (native, over_http)]
    assert refused[0] is refused[1], (name, native, over_http)
    return refused[0]


@pytest.mark.parametrize("failure", ["agent", "source", "both"])
async def test_a_failed_phase_gives_its_named_reads_back_only_while_the_run_stands_still(client, db, monkeypatch,
                                                                                       failure):
    await _deny_for_engineer(db, "get_jira_ticket")
    world = await _phase(db, monkeypatch, allowlist=[SEARCH, PAGE, TICKETS, "get_jira_ticket"], denylist=[PAGE],
                         deny_patterns=["search_jira*"])
    await _fail_phase(world, monkeypatch, failure)
    for name in (SEARCH, PAGE, TICKETS, "get_jira_ticket"):
        assert await _refused_on_both_ways(client, world, name), (name, "a running phase that failed has no tools")
    for status in ("paused", "waiting"):
        world.run.status = status
        await db.commit()
        assert not await _refused_on_both_ways(client, world, SEARCH), "named, and denied by nobody"
        for name in (PAGE, TICKETS, "get_jira_ticket"):
            assert await _refused_on_both_ways(client, world, name), (name, "by name, by pattern, by the agent")


async def test_a_call_without_the_runs_session_is_not_narrowed_by_its_phase(client, db, monkeypatch):
    world = await _phase(db, monkeypatch, allowlist=[], deny_patterns=["search_confluence*"])
    world.headers.pop("X-Octryx-Session")
    assert (await _post(client, world, SEARCH)).get("reason") != DENIED
