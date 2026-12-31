"""The pack drafts in an active workflow phase: only what the phase names, for a run and an agent the caller may use,
and never while the terminal is in plan mode."""

from __future__ import annotations

import copy

import pytest
from sqlalchemy import select, update

from app.models import AgentDefinition, AgentDefinitionRevision
from app.models.runtime.flow_definition import FlowDefinitionVersion
from app.services.agent_gateway.capability import PLATFORM_MCP_TOOL_PREFIX
from app.services.agent_gateway.policy import load_workspace_policy
from app.services.gateway_actions.tool_decision import decide_tool_check
from app.tool_contracts.surfaces import SESSION_CHANGE_TOOLS
from tests.knowledge_evidence_seed_support import seed_member
from tests.mcp_native_support import native_token
from tests.scripted_pool_support import scripted_pool  # noqa: F401 - fixture
from tests.services.governance.test_session_mcp_change_tools import (
    ARGUMENTS,
    CREATE,
    SCOPES,
    _assert_locked,
    _call,
    _found,
    _run_world,
)

pytestmark = [pytest.mark.asyncio, pytest.mark.usefixtures("scripted_pool")]
DRAFTS = sorted(SESSION_CHANGE_TOOLS)


async def _change_world(db, monkeypatch, *, allow: tuple[str, ...] = (CREATE,)):
    world = await _run_world(db, monkeypatch, capability="change", allow=list(allow))
    assert await _found(world) == set(allow), "the entitled case"
    return world


async def _pin(world, **config) -> None:
    # The run's pinned version, as an older or imported one may read (publishing refuses some of these).
    version = await world.db.get(FlowDefinitionVersion, world.run.flow_definition_version_id)
    pinned = copy.deepcopy(version.definition_json)
    next(node for node in pinned["nodes"] if node["id"] == "work")["config"].update(config)
    version.definition_json = pinned
    await world.db.commit()


async def _hook(world, mode: str, tool: str = PLATFORM_MCP_TOOL_PREFIX + CREATE, **tool_input) -> dict:
    policy = (await load_workspace_policy(world.db, world.workspace)).policy
    answer = await decide_tool_check(
        world.db, session=world.gateway, session_key=world.key, policy=policy,
        hook_input={"hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": tool_input or ARGUMENTS,
                    "cwd": "/Users/dev/work/pay", "permission_mode": mode})
    await world.db.commit()
    return answer


@pytest.mark.parametrize("policy", [
    {"allowlist": []},
    {},
    {"allowlist": ["knowledge_search"]},
    {"allow_patterns": ["pack_draft_*"]},
    {"allowlist": DRAFTS, "denylist": DRAFTS},
    {"allowlist": DRAFTS, "deny_patterns": ["pack_draft_*"]},
], ids=["empty-allow", "no-policy", "not-named", "only-a-pattern", "denied", "denied-by-pattern"])
async def test_a_change_phase_that_does_not_allow_a_draft_by_name_locks_it(db, monkeypatch, policy):
    world = await _change_world(db, monkeypatch)
    await _pin(world, tool_policy=policy)
    await _assert_locked(world)


async def test_a_deny_pattern_takes_only_the_drafts_it_matches(db, monkeypatch):
    world = await _change_world(db, monkeypatch, allow=tuple(DRAFTS))
    await _pin(world, tool_policy={"allowlist": DRAFTS, "deny_patterns": ["*_finalize"]})
    assert await _found(world) == SESSION_CHANGE_TOOLS - {"pack_draft_finalize"}


@pytest.mark.parametrize("state", ["inactive", "unpublished", "unnamed"])
async def test_a_phase_without_a_runnable_agent_offers_no_draft(db, monkeypatch, state):
    world = await _change_world(db, monkeypatch)
    engineer = (await db.execute(select(AgentDefinition).where(AgentDefinition.builtin_key == "engineer"))).scalar_one()
    if state == "inactive":
        engineer.is_active = False
    elif state == "unpublished":
        await db.execute(update(AgentDefinitionRevision).where(
            AgentDefinitionRevision.definition_id == engineer.id,
            AgentDefinitionRevision.status == "published").values(status="superseded"))
    else:
        await _pin(world, agent="")
    await db.commit()
    await _assert_locked(world)


async def test_a_phase_whose_specification_the_caller_cannot_see_offers_no_draft(db, monkeypatch):
    world = await _change_world(db, monkeypatch)
    await _pin(world, inputs=["spec"])
    await _assert_locked(world)


async def test_a_caller_who_may_only_read_the_run_gets_no_draft(db, monkeypatch):
    world = await _change_world(db, monkeypatch)
    world.run.requested_by = await seed_member(db, workspace_id=world.workspace, role="member")
    await db.commit()
    await _assert_locked(world)


async def test_another_member_with_the_session_key_gets_no_draft(db, monkeypatch):
    world = await _change_world(db, monkeypatch)
    other = await seed_member(db, workspace_id=world.workspace, role="member")
    await db.commit()
    world.token = await native_token(db, user_id=other, scopes=list(SCOPES))
    await _assert_locked(world)


async def test_plan_mode_of_the_terminal_locks_the_drafts_inside_a_run(db, monkeypatch):
    world = await _change_world(db, monkeypatch)
    assert (await _hook(world, "plan"))["decision"] == "allow", "the check records the mode, the endpoint refuses"
    await _assert_locked(world)
    claimed, _ = await _call(world, CREATE, {**ARGUMENTS, "permission_mode": "default"})
    assert claimed["reason"] == "tool_not_offered", "a call never states its own mode"
    await _hook(world, "plan", permission_mode="default")
    await _assert_locked(world)
    await _hook(world, "default")
    assert await _found(world) == {CREATE}


async def test_a_refused_check_records_plan_mode_too(db, monkeypatch):
    world = await _change_world(db, monkeypatch)
    assert (await _hook(world, "plan", "Bash", command="git push --force origin main"))["decision"] == "deny"
    await _assert_locked(world)


async def test_a_run_session_no_tool_check_has_seen_gets_no_draft(db, monkeypatch):
    world = await _change_world(db, monkeypatch)
    metadata = dict(world.gateway.metadata_)
    metadata.pop("current_permission_mode", None)
    world.gateway.metadata_ = metadata
    await db.commit()
    await _assert_locked(world)
