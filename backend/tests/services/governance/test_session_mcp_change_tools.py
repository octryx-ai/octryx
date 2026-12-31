"""The Engineering Knowledge Pack drafts on the session MCP endpoint: found and called over the native protocol by a
session that may change, each call approved in Octryx; neither offered nor dispatched to one that only reads."""

from __future__ import annotations

import copy
import json
import uuid
from types import SimpleNamespace

import pytest
from sqlalchemy import func, select

from app.models import DeviceJob, EngineeringKnowledgePackVersion, Project, Session, UserDevice
from app.services.agent_gateway.capability import PLATFORM_MCP_TOOL_PREFIX, enforce_capability
from app.services.approval_resolution.resolution_service import resolve_approval_request
from app.services.devices.run_trace import GATEWAY_JOB_KEY
from app.services.workflow_runs.octryx.attach import attach
from app.services.workflow_runs.records import new_chat_session, start_run
from app.tool_contracts.classification import CHANGE_ONLY_DEFINITION_NAMES
from app.tool_contracts.surfaces import SESSION_CHANGE_TOOLS
from tests.knowledge_evidence_seed_support import fetch_user, seed_member, seed_workspace
from tests.mcp_claude_code_parity_support import SCOPES, _gateway_session, _native
from tests.mcp_native_support import mcp_request, native_token
from tests.phased_workflow_fixtures import PHASE, phased_definition, publish_phased
from tests.scripted_pool_support import scripted_pool  # noqa: F401 - fixture

pytestmark = pytest.mark.asyncio
CREATE = "pack_draft_create"
ARGUMENTS = {"pack_name": "Java 21", "stack_key": "java", "source_versions": {"java": "17"},
             "target_versions": {"java": "21"}}


async def _world(db, monkeypatch, *, mode: str | None = "default", role: str = "member", config: dict | None = None,
                 scopes: tuple[str, ...] = SCOPES) -> SimpleNamespace:
    # A launcher session whose last tool check ran in mode (None: no tool check has classed it yet).
    _native(db, monkeypatch)
    workspace = await seed_workspace(db)
    member = await seed_member(db, workspace_id=workspace, role=role)
    if config:
        project = await db.get(Project, workspace)
        project.config = {**(project.config or {}), **config}
    key = str(uuid.uuid4())
    gateway = await _gateway_session(db, member, workspace, key)
    await db.commit()
    world = SimpleNamespace(db=db, workspace=workspace, member=member, key=key, gateway=gateway,
                            headers={"X-Octryx-Workspace": workspace, "X-Octryx-Session": key},
                            token=await native_token(db, user_id=member, scopes=list(scopes)))
    if mode is not None:
        await _tool_check(world, mode)
    return world


async def _tool_check(world, mode: str) -> None:
    # The launcher's real PreToolUse check of the MCP call itself.
    hook = {"tool_name": PLATFORM_MCP_TOOL_PREFIX + CREATE, "tool_input": ARGUMENTS, "cwd": "/Users/dev/work/pay",
            "permission_mode": mode}
    assert await enforce_capability(world.db, session=world.gateway, session_key=world.key, hook_input=hook) is None
    await world.db.commit()


async def _call(world, name: str, arguments: dict) -> tuple[dict, bool]:
    answer = await mcp_request(world.token, "tools/call", {"name": name, "arguments": arguments}, world.headers)
    return json.loads(answer["result"]["content"][0]["text"]), bool(answer["result"].get("isError"))


async def _found(world, names=SESSION_CHANGE_TOOLS) -> set[str]:
    answer, _ = await _call(world, "tool_search", {"query": "select:" + ",".join(sorted(names))})
    return {tool["name"] for tool in answer["tools"]} & set(names)


async def _drafts(world) -> int:
    return (await world.db.execute(select(func.count(EngineeringKnowledgePackVersion.id)))).scalar_one()


async def _assert_locked(world) -> None:
    before = await _drafts(world)
    assert await _found(world) == set()
    for name in sorted(SESSION_CHANGE_TOOLS):
        for called, arguments in ((name, ARGUMENTS), ("tool_call", {"name": name, "arguments": ARGUMENTS})):
            refused, _ = await _call(world, called, arguments)
            assert refused["reason"] == "tool_not_offered", (called, name, refused)
    assert await _drafts(world) == before


async def test_a_change_session_finds_the_drafts_and_each_call_waits_for_approval(db, monkeypatch):
    world = await _world(db, monkeypatch)
    assert await _found(world) == set(SESSION_CHANGE_TOOLS)
    listed = (await mcp_request(world.token, "tools/list", headers=world.headers))["result"]["tools"]
    assert set(SESSION_CHANGE_TOOLS) <= {tool["name"] for tool in listed}, "loaded by the search"

    before = await _drafts(world)
    held, failed = await _call(world, CREATE, ARGUMENTS)
    assert failed and held["approval_required"] is True and held["approval_id"], held
    assert await _drafts(world) == before, "nothing is written before the approval"
    await resolve_approval_request(db, approval_id=held["approval_id"], resolved_by=world.member, status="approved")
    await db.commit()
    done, failed = await _call(world, CREATE, ARGUMENTS)
    assert not failed and done["status"] == "draft", done
    assert await _drafts(world) == before + 1

    again, failed = await _call(world, "pack_draft_finalize", {"pack_version_id": done["pack_version_id"]})
    assert failed and again["approval_required"] is True, "one approval never covers another call"


async def test_no_other_change_only_tool_reaches_the_endpoint(db, monkeypatch):
    world = await _world(db, monkeypatch)
    others = sorted(CHANGE_ONLY_DEFINITION_NAMES - SESSION_CHANGE_TOOLS)
    for start in range(0, len(others), 15):
        assert await _found(world, set(others[start:start + 15])) == set()


@pytest.mark.parametrize("mode, role, config", [
    ("plan", "member", None),
    (None, "member", None),
    ("default", "viewer", None),
    ("default", "member", {"agent_gateway_policy": {"free_sessions": "read_only"}}),
    ("default", "member", {"tool_policy": {"mode": "read_only"}}),
    ("default", "member", {"tool_policy": {"mode": "read_only", "denylist": ["web_search"]}}),
    ("default", "member", {"tool_policy": {"denylist": sorted(SESSION_CHANGE_TOOLS)}}),
], ids=["plan", "unclassed", "viewer", "read-only-sessions", "read-only-project", "read-only-with-rules", "denied"])
async def test_a_session_that_only_reads_is_neither_offered_nor_dispatched(db, monkeypatch, mode, role, config):
    await _assert_locked(await _world(db, monkeypatch, mode=mode, role=role, config=config))


async def test_switching_to_plan_mode_locks_a_draft_the_session_already_loaded(db, monkeypatch):
    world = await _world(db, monkeypatch)
    assert await _found(world) == set(SESSION_CHANGE_TOOLS)
    await _tool_check(world, "plan")
    await _assert_locked(world)


async def test_a_connection_without_a_launcher_session_is_not_a_change_run(db, monkeypatch):
    world = await _world(db, monkeypatch)
    world.headers.pop("X-Octryx-Session")
    await _assert_locked(world)


async def test_a_grant_without_the_write_scope_is_refused(db, monkeypatch):
    world = await _world(db, monkeypatch, scopes=("knowledge:read",))
    refused, _ = await _call(world, CREATE, ARGUMENTS)
    assert refused["state"] == "denied" and refused["required_scope"] == "knowledge:write", refused


async def test_a_plan_turn_of_a_runner_job_stays_locked_whatever_the_hook_reported(db, monkeypatch):
    world = await _world(db, monkeypatch)
    runner = UserDevice(owner_user_id=world.member, name="Runner", name_key="runner", os="linux", public_key="k")
    thread = Session(user_id=world.member, project_id=world.workspace, agent_type="diagnosis", metadata_={})
    db.add_all([runner, thread])
    await db.flush()
    job = DeviceJob(device_id=runner.id, owner_user_id=world.member, session_id=thread.id, folder="/workspace/run",
                    workspace_id=world.workspace, profile="governed", status="running", turn_count=1,
                    turn_prompt="Plan", turn_state="running", turn_id=uuid.uuid4().hex, turn_permission_mode="plan")
    db.add(job)
    await db.flush()
    world.gateway.metadata_ = {**world.gateway.metadata_, GATEWAY_JOB_KEY: job.id}
    await db.commit()
    await _assert_locked(world)
    job.turn_permission_mode = "default"
    await db.commit()
    assert await _found(world) == set(SESSION_CHANGE_TOOLS)


async def _run_world(db, monkeypatch, *, capability: str, allow: list[str], role: str = "member",
                     scopes: tuple[str, ...] = SCOPES) -> SimpleNamespace:
    world = await _world(db, monkeypatch, role=role, scopes=scopes)
    definition = phased_definition()
    phase = copy.deepcopy(PHASE)
    phase["workflow_contract"]["capability_class"] = capability
    phase["tool_policy"]["allowlist"] = ["knowledge_search", *allow]
    next(node for node in definition["nodes"] if node["id"] == "work")["config"] = phase
    user = await fetch_user(db, world.member)
    world.run = await start_run(db, user=user, workflow_key=await publish_phased(db, definition),
                                project_id=world.workspace, work_item_id=None,
                                session=await new_chat_session(db, user, world.workspace))
    await attach(db, gateway_session=world.gateway, user=user, workspace_id=world.workspace, run=world.run)
    await db.commit()
    return world


@pytest.mark.usefixtures("scripted_pool")
async def test_a_change_phase_offers_exactly_the_drafts_it_allows(db, monkeypatch):
    world = await _run_world(db, monkeypatch, capability="change", allow=[CREATE])
    assert await _found(world) == {CREATE}
    held, _ = await _call(world, CREATE, ARGUMENTS)
    assert held["approval_required"] is True, held
    refused, _ = await _call(world, "pack_draft_finalize", {"pack_key": "java"})
    assert refused["reason"] == "tool_not_offered", "outside the phase, also when called by its own name"
    world.run.status = "paused"
    await db.commit()
    await _assert_locked(world)


@pytest.mark.usefixtures("scripted_pool")
async def test_a_reading_phase_locks_the_drafts_though_the_session_could_change_before(db, monkeypatch):
    await _assert_locked(await _run_world(db, monkeypatch, capability="read_only", allow=[]))
