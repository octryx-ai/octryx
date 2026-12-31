"""The tools the session MCP endpoint registers by hand pass the same phase, role, class and approval checks as the
registry's; a phase's deny patterns reach names no contract lists."""

from __future__ import annotations

import pytest
from sqlalchemy import func, select

from app.models import Approval, KnowledgeSourceRevision
from app.services.approval_resolution.resolution_service import resolve_approval_request
from app.services.knowledge.episodes import writer
from app.services.knowledge.episodes.policy import set_episodes_accepted
from app.services.mcp_knowledge_protocol import build_knowledge_mcp_server
from app.services.mcp_parity_dispatch import PARITY_MCP_TOOLS
from app.tool_contracts.capability_requirements import CAPABILITY_READ_ONLY, is_known_tool
from app.tool_contracts.session_rights import ENDPOINT_TOOL_CLASSES, REGISTRY_TWINS, session_tool_class
from app.tools.registry import TOOL_REGISTRY
from tests.knowledge_evidence_runtime_support import build_runtime
from tests.knowledge_runtime_support import set_evidence_runtime
from tests.mcp_claude_code_parity_support import SCOPES
from tests.mcp_native_support import mcp_request
from tests.scripted_pool_support import scripted_pool  # noqa: F401 - fixture
from tests.services.governance.test_session_mcp_change_phases import _pin
from tests.services.governance.test_session_mcp_change_tools import _call, _found, _run_world, _tool_check, _world

pytestmark = pytest.mark.asyncio
EPISODE, INGEST, JIRA = "episode_summary", "session_ingest", "create_jira_ticket"
SUMMARY = {"summary": "Shipping is free from 50 francs.", "client_session_id": "claude-code-7f3a"}
ALL_SCOPES = (*SCOPES, "session:write", "write", "work:manage")
ISSUE = {"project_key": "SHOP", "summary": "Free shipping from 50 francs", "issue_type": "Task"}
JIRA_ON = {"connectors": {"jira": {"enabled": True}}}
JIRA_GRANTED = {**JIRA_ON, "tool_policy": {"high_risk_grants": [JIRA]}}


@pytest.fixture
def episodes(monkeypatch):
    runtime, _, _ = build_runtime()
    set_evidence_runtime(runtime)
    monkeypatch.setattr(writer, "public_origin", lambda: "https://octryx.example.test")
    yield
    set_evidence_runtime(None)


def _arguments(world, name: str) -> dict:
    project = {"project_id": world.workspace}
    return {EPISODE: SUMMARY, INGEST: {**project, "summary": "Done"}, "approval_request": {**project, "action": "Ship"},
            "code_graph_search": {**project, "query": "Cart"}, "code_graph_impact": {**project, "symbol": "Cart"},
            "work_item_analyze": {"work_item_id": "ACME-1"}, JIRA: ISSUE,
            "search_confluence": {"query": "shipping"}}.get(name, {})


async def _answers(world, name: str) -> list[tuple[dict, bool]]:
    arguments = _arguments(world, name)
    return [await _call(world, name, arguments),
            await _call(world, "tool_call", {"name": name, "arguments": arguments})]


async def _listed(world) -> set[str]:
    answer = await mcp_request(world.token, "tools/list", headers=world.headers)
    return {tool["name"] for tool in answer["result"]["tools"]}


async def _assert_locked(world, *names: str) -> None:
    assert await _found(world, names) == set() and not set(names) & await _listed(world)
    for name in names:
        for refused, _ in await _answers(world, name):
            assert refused.get("reason") == "tool_not_offered", (name, refused)


async def _count(world, column) -> int:
    return (await world.db.execute(select(func.count(column)))).scalar_one()


async def test_every_hand_written_tool_has_a_known_class_and_only_these_write():
    names = build_knowledge_mcp_server().own_tool_names()
    run_tools = {name for name in names if PARITY_MCP_TOOLS.get(name, (None, ""))[1].startswith("workflow:")}
    unknown = {name for name in names - run_tools if not is_known_tool(name)}
    assert unknown == {*ENDPOINT_TOOL_CLASSES, *REGISTRY_TWINS}
    assert {name for name in names - run_tools if session_tool_class(name) != CAPABILITY_READ_ONLY} == {EPISODE, INGEST}


async def test_an_episode_waits_for_approval_and_is_then_written_once(db, monkeypatch, episodes):
    world = await _world(db, monkeypatch)
    await set_episodes_accepted(db, world.workspace, accepted=True)
    await db.commit()
    assert await _found(world, {EPISODE}) == {EPISODE}
    held = [answer for answer, _ in await _answers(world, EPISODE)]
    assert all(answer.get("approval_required") is True for answer in held), held
    assert held[0]["approval_id"] == held[1]["approval_id"], "both ways ask for the same call"
    assert await _count(world, KnowledgeSourceRevision.id) == 0
    await resolve_approval_request(db, approval_id=held[0]["approval_id"], resolved_by=world.member, status="approved")
    await db.commit()
    other, _ = await _call(world, EPISODE, {**SUMMARY, "summary": "Something else."})
    assert other.get("approval_required") is True, "an approval covers exactly its own call"
    done, _ = await _call(world, EPISODE, SUMMARY)
    assert done["state"] == "recorded", done
    again, _ = await _call(world, EPISODE, SUMMARY)
    assert again.get("approval_required") is True and await _count(world, KnowledgeSourceRevision.id) == 1


@pytest.mark.parametrize("mode, role, config", [
    ("plan", "member", None),
    (None, "member", None),
    ("default", "viewer", None),
    ("default", "member", {"agent_gateway_policy": {"free_sessions": "read_only"}}),
    ("default", "member", {"tool_policy": {"mode": "read_only"}}),
], ids=["plan", "unclassed", "viewer", "read-only-sessions", "read-only-project"])
async def test_a_reading_session_reaches_no_hand_written_write(db, monkeypatch, mode, role, config):
    world = await _world(db, monkeypatch, mode=mode, role=role, config=config, scopes=ALL_SCOPES)
    await _assert_locked(world, EPISODE, INGEST)
    assert await _count(world, Approval.id) == 0, "nobody is asked for a call that may not run"
    assert await _found(world, {"code_graph_search"}) == {"code_graph_search"}, "reads stay"


async def test_plan_mode_locks_an_episode_tool_the_session_already_loaded(db, monkeypatch):
    world = await _world(db, monkeypatch)
    assert await _found(world, {EPISODE}) == {EPISODE}
    await _tool_check(world, "plan")
    await _assert_locked(world, EPISODE)


async def test_a_workspace_that_denies_the_registry_twin_denies_the_episode_too(db, monkeypatch):
    world = await _world(db, monkeypatch, config={"tool_policy": {"denylist": [REGISTRY_TWINS[EPISODE]]}})
    await _assert_locked(world, EPISODE)


async def test_a_client_without_a_session_needs_the_role_and_an_approval_for_an_episode(db, monkeypatch):
    world = await _world(db, monkeypatch)
    world.headers.pop("X-Octryx-Session")
    for held, _ in await _answers(world, EPISODE):
        assert held.get("approval_required") is True, held
    viewer = await _world(db, monkeypatch, role="viewer")
    viewer.headers.pop("X-Octryx-Session")
    await _assert_locked(viewer, EPISODE)


async def test_an_episode_without_the_write_scope_is_refused_and_nobody_is_asked(db, monkeypatch):
    world = await _world(db, monkeypatch, scopes=("knowledge:read",))
    refused, _ = await _call(world, EPISODE, SUMMARY)
    assert refused["state"] == "denied" and await _count(world, Approval.id) == 0


@pytest.mark.usefixtures("scripted_pool")
async def test_a_phase_that_does_not_name_them_locks_all_six(db, monkeypatch):
    world = await _run_world(db, monkeypatch, capability="change", allow=[], scopes=ALL_SCOPES)
    names = (EPISODE, INGEST, "approval_request", "code_graph_search", "code_graph_impact", "work_item_analyze")
    await _assert_locked(world, *names)
    status, _ = await _call(world, "workflow_run_status", {})
    assert status.get("reason") != "tool_not_offered", "the run's own tools stay"


@pytest.mark.usefixtures("scripted_pool")
async def test_a_phase_opens_the_episode_by_its_name_and_only_with_the_change_class(db, monkeypatch):
    world = await _run_world(db, monkeypatch, capability="change", allow=[])
    await _pin(world, tool_policy={"allowlist": [EPISODE]})
    assert await _found(world, {EPISODE, INGEST}) == {EPISODE}
    for held, _ in await _answers(world, EPISODE):
        assert held.get("approval_required") is True, held
    for denied in ({"denylist": [REGISTRY_TWINS[EPISODE]]}, {"deny_patterns": ["knowledge_episode_*"]}):
        await _pin(world, tool_policy={"allowlist": [EPISODE, "knowledge_search"], **denied})
        await _assert_locked(world, EPISODE)


@pytest.mark.usefixtures("scripted_pool")
async def test_a_reading_phase_that_names_the_episode_keeps_it_locked(db, monkeypatch):
    world = await _run_world(db, monkeypatch, capability="read_only", allow=[])
    await _pin(world, tool_policy={"allowlist": [EPISODE, "knowledge_search"]})
    await _assert_locked(world, EPISODE)


@pytest.mark.usefixtures("scripted_pool")
async def test_a_deny_pattern_holds_where_the_phase_lists_no_tools(db, monkeypatch):
    world = await _run_world(db, monkeypatch, capability="read_only", allow=[])
    await _pin(world, tool_policy={"allowlist": []})
    assert await _found(world, {"code_graph_search", "code_graph_impact"}) == {"code_graph_search", "code_graph_impact"}
    await _pin(world, tool_policy={"allowlist": [], "deny_patterns": ["search_confluence*", "code_graph_*"]})
    await _assert_locked(world, "search_confluence", "code_graph_search", "code_graph_impact")
    assert "knowledge_search" in await _listed(world), "only what the pattern matches"


@pytest.mark.usefixtures("scripted_pool")
async def test_a_phase_that_denies_all_it_names_does_not_open_the_rest(db, monkeypatch):
    world = await _run_world(db, monkeypatch, capability="change", allow=[])
    await _pin(world, tool_policy={"allowlist": ["knowledge_changes"], "deny_patterns": ["knowledge_changes"]})
    await _assert_locked(world, "knowledge_changes", "knowledge_search", "product_run_list")


@pytest.fixture
def jira(monkeypatch) -> list[dict]:
    created: list[dict] = []

    async def execute(params, context):
        created.append(params)
        return {"key": "SHOP-1"}

    monkeypatch.setattr(TOOL_REGISTRY[JIRA], "execute", execute)
    return created


@pytest.mark.parametrize("with_session", [True, False], ids=["session", "no-session"])
async def test_a_built_in_connector_write_waits_for_approval(db, monkeypatch, jira, with_session):
    world = await _world(db, monkeypatch, config=JIRA_GRANTED)
    if not with_session:
        world.headers.pop("X-Octryx-Session")
    assert await _found(world, {JIRA}) == {JIRA}
    held = [answer for answer, _ in await _answers(world, JIRA)]
    assert all(answer.get("approval_required") is True for answer in held) and jira == [], held
    await resolve_approval_request(db, approval_id=held[0]["approval_id"], resolved_by=world.member, status="approved")
    await db.commit()
    done, failed = await _call(world, JIRA, ISSUE)
    assert not failed and done["key"] == "SHOP-1" and len(jira) == 1, done


async def test_a_connector_write_the_workspace_never_granted_is_refused_and_nobody_is_asked(db, monkeypatch, jira):
    world = await _world(db, monkeypatch, config=JIRA_ON)
    for refused, failed in await _answers(world, JIRA):
        assert failed and refused["policy_decision"]["reason"] == "high_risk_tool_requires_explicit_allow", refused
    assert jira == [] and await _count(world, Approval.id) == 0


@pytest.mark.parametrize("mode, role, with_session", [("plan", "member", True), (None, "member", True),
                                                      ("default", "viewer", True), ("default", "viewer", False)])
async def test_a_reader_reaches_no_connector_write(db, monkeypatch, jira, mode, role, with_session):
    world = await _world(db, monkeypatch, mode=mode, role=role, config=JIRA_GRANTED)
    if not with_session:
        world.headers.pop("X-Octryx-Session")
    await _assert_locked(world, JIRA)
    assert jira == []
