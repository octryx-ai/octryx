from __future__ import annotations

import uuid

import pytest

from app.models import DeviceJob, Session
from app.services.agent_gateway.capability import enforce_capability
from app.services.agent_gateway.identity import GatewayIdentity
from app.services.devices.run_trace import GATEWAY_JOB_KEY
from app.services.gateway_actions.sessions import get_or_create_gateway_session
from tests.knowledge_evidence_seed_support import fetch_user, seed_member, seed_workspace

ROOT = "/work/repo"
# As the launcher sends a Codex call: a patch split per file, a shell command as Bash.
CODEX_WRITES = [
    {"tool_name": "Write", "tool_input": {"file_path": f"{ROOT}/src/new.py", "codex_patch": True}},
    {"tool_name": "Edit", "tool_input": {"file_path": f"{ROOT}/src/app.py", "codex_patch": True}},
    {"tool_name": "Bash", "tool_input": {"command": "touch notes.md"}},
]
CODEX_READ = {"tool_name": "Bash", "tool_input": {"command": "git status"}}


async def _gateway(db):
    workspace_id = await seed_workspace(db)
    user = await fetch_user(db, await seed_member(db, workspace_id=workspace_id, role="member"))
    session_key = str(uuid.uuid4())
    gateway = await get_or_create_gateway_session(db, GatewayIdentity(
        user=user, grant_id="gw", oauth_client_id="octryx", workspace_id=workspace_id, session_key=session_key,
        work_item_key=""))
    await db.commit()
    return gateway, session_key


async def _decide(db, gateway, session_key, call, mode):
    hook_input = {"hook_event_name": "PreToolUse", "cwd": ROOT, **call, **({"permission_mode": mode} if mode else {})}
    decision = await enforce_capability(db, session=gateway, session_key=session_key, hook_input=hook_input)
    return decision.reason if decision is not None and decision.decision == "deny" else "allowed"


@pytest.mark.asyncio
async def test_a_codex_plan_turns_writes_are_refused_and_its_reads_pass(db):
    gateway, session_key = await _gateway(db)

    assert [await _decide(db, gateway, session_key, call, "plan") for call in CODEX_WRITES] == [
        "capability_read_only"] * 3
    assert await _decide(db, gateway, session_key, CODEX_READ, "plan") == "allowed"
    assert await _decide(db, gateway, session_key, CODEX_WRITES[0], "") == "allowed"


@pytest.mark.parametrize(("engine", "child", "edit"), [
    ("", None, "allowed"),  # Claude Code: the person approved the plan (ExitPlanMode), the turn now edits
    ("codex", None, "capability_read_only"),
    ("", {"read_only": True}, "capability_read_only"),
])
@pytest.mark.asyncio
async def test_a_plan_job_stays_read_only_unless_a_person_let_claude_code_leave_the_plan(db, engine, child, edit):
    from app.services.agent_gateway.engine_keys import SESSION_ENGINE_KEY
    from app.services.session_contracts.child_limits import CHILD_TASK_KEY, ORIGIN_CHILD

    gateway, session_key = await _gateway(db)
    chat = Session(user_id=gateway.user_id, project_id=gateway.project_id, agent_type="diagnosis",
                   origin=ORIGIN_CHILD if child else "device_chat",
                   metadata_={CHILD_TASK_KEY: {"title": "t", "prompt": "p", **child}} if child else {})
    db.add(chat)
    await db.flush()
    job = DeviceJob(owner_user_id=gateway.user_id, session_id=chat.id, workspace_id=gateway.project_id,
                    folder=ROOT, profile="governed", turn_permission_mode="plan")
    db.add(job)
    await db.flush()
    gateway.metadata_ = {**dict(gateway.metadata_ or {}), GATEWAY_JOB_KEY: job.id,
                         **({SESSION_ENGINE_KEY: engine} if engine else {})}
    await db.commit()

    assert await _decide(db, gateway, session_key, CODEX_WRITES[1], "acceptEdits") == edit
    assert await _decide(db, gateway, session_key, CODEX_WRITES[2], "acceptEdits") == (
        "allowed" if edit == "allowed" else "capability_read_only")

    job.turn_permission_mode = "acceptEdits"
    await db.commit()
    assert await _decide(db, gateway, session_key, CODEX_WRITES[0], "acceptEdits") == "allowed"


@pytest.mark.asyncio
async def test_a_plan_turn_judges_monitor_like_bash_and_refuses_unknown_tools(db):
    gateway, session_key = await _gateway(db)

    decided = [await _decide(db, gateway, session_key, call, "plan") for call in (
        {"tool_name": "Monitor", "tool_input": {"command": "rm -rf src"}},
        {"tool_name": "Monitor", "tool_input": {"command": "git status"}},
        {"tool_name": "mcp__github__create_or_update_file", "tool_input": {"path": "a.py", "content": "x"}})]

    assert decided == ["capability_read_only", "allowed", "tool_not_classified"]
