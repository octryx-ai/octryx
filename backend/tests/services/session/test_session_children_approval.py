from __future__ import annotations

import uuid

import pytest

from app.models import DeviceJob, Session
from app.services.agent_gateway.capability import PLATFORM_MCP_TOOL_PREFIX, enforce_capability
from app.services.devices.run_trace import GATEWAY_JOB_KEY
from app.services.gateway_contract.agent import EXTERNAL_AGENT_TYPE
from app.services.mcp_governed_knowledge import WRITE_SCOPE, McpCaller
from app.services.mcp_registry_tools import call_registry_tool
from app.services.run_capability.worker_profiles import worker_tool_context_state
from app.services.session.children.slots import children_of
from app.services.session_contracts.child_limits import BYPASS_MODE, CHILD_TOOL
from app.services.tool_approval.gate import enforce_tool_approval
from app.tools.context import ToolContext
from app.tools.session_children_tool import StartChildSessionsTool
from tests.devices.test_agent_runtime_pool import _runner
from tests.devices.test_runner_pool import _runners_on  # noqa: F401 - the server runners are on

PARAMS = {"tasks": [{"title": "Map the order API", "prompt": "List every order endpoint."}]}


def _context(db, user, project, parent, *, mode: str = "", policy: dict | None = None) -> ToolContext:
    config = {**(project.config or {}), **({"approval_policy": policy} if policy else {})}
    context = ToolContext(user_id=user.id, project_ids=[project.id], roles=["member"], session_id=parent.id,
                          project_config=config, db=db, run_capability=worker_tool_context_state("mcp_session"))
    context.turn_permission_mode = mode
    return context


async def _parent(db, user, project) -> Session:
    parent = Session(user_id=user.id, project_id=project.id, agent_type="diagnosis", origin="device_chat",
                     metadata_={})
    db.add(parent)
    await db.commit()
    return parent


@pytest.mark.asyncio
async def test_a_device_session_asks_the_person_to_approve_each_fan_out(client, db, auth_user):
    _runner_device, project = await _runner(client, db)
    parent = await _parent(db, auth_user, project)

    blocked = await enforce_tool_approval(CHILD_TOOL, PARAMS, _context(db, auth_user, project, parent))

    assert blocked is not None and blocked["approval_required"] is True and blocked["approval_id"]


@pytest.mark.asyncio
async def test_a_bypass_turn_starts_children_without_asking_again(client, db, auth_user):
    _runner_device, project = await _runner(client, db)
    parent = await _parent(db, auth_user, project)

    assert await enforce_tool_approval(CHILD_TOOL, PARAMS,
                                       _context(db, auth_user, project, parent, mode=BYPASS_MODE)) is None


@pytest.mark.asyncio
async def test_a_workspace_rule_asks_even_in_a_bypass_turn(client, db, auth_user):
    _runner_device, project = await _runner(client, db)
    parent = await _parent(db, auth_user, project)
    policy = {"mode": "add", "require_for_risks": [], "require_for_tools": [CHILD_TOOL], "exempt_tools": []}

    blocked = await enforce_tool_approval(CHILD_TOOL, PARAMS,
                                          _context(db, auth_user, project, parent, mode=BYPASS_MODE, policy=policy))

    assert blocked is not None and blocked["approval_required"] is True


@pytest.mark.asyncio
async def test_over_mcp_the_turns_mode_comes_from_its_device_job_and_children_nest_under_its_thread(
        client, db, auth_user):
    runner, project = await _runner(client, db)
    parent = await _parent(db, auth_user, project)
    job = DeviceJob(device_id=runner.id, owner_user_id=auth_user.id, session_id=parent.id, workspace_id=project.id,
                    folder="/workspace/run", profile="governed", status="running", turn_count=1, turn_prompt="Plan",
                    turn_state="running", turn_id=uuid.uuid4().hex, turn_permission_mode=BYPASS_MODE)
    db.add(job)
    await db.flush()
    key = str(uuid.uuid4())
    gateway = Session(user_id=auth_user.id, project_id=project.id, agent_type=EXTERNAL_AGENT_TYPE,
                      origin="model_gateway", metadata_={"gateway_session_key": key, GATEWAY_JOB_KEY: job.id})
    db.add(gateway)
    await db.commit()
    # The launcher's tool check of this very call classes the session; an unchecked one only reads.
    hook = {"tool_name": PLATFORM_MCP_TOOL_PREFIX + CHILD_TOOL, "tool_input": PARAMS, "cwd": "/workspace/run",
            "permission_mode": BYPASS_MODE}
    assert await enforce_capability(db, session=gateway, session_key=key, hook_input=hook) is None
    await db.commit()
    caller = McpCaller(user_id=auth_user.id, grant_id=None, scopes=(WRITE_SCOPE,), bound_project_ids=(project.id,),
                       session_key=key)

    answer = await call_registry_tool(db, caller=caller, tool_name=CHILD_TOOL, arguments=PARAMS, skip=frozenset(),
                                      run_tools=None)
    await db.commit()

    assert answer.get("state") == "started", answer
    (child,) = await children_of(db, parent.id)
    assert child.metadata_["title"] == "Map the order API"


@pytest.mark.asyncio
async def test_a_session_outside_the_calls_workspace_cannot_start_children(client, db, auth_user):
    _runner_device, project = await _runner(client, db)
    activity = Session(user_id=auth_user.id, project_id=None, agent_type="diagnosis", origin="mcp", metadata_={})
    db.add(activity)
    await db.commit()
    context = _context(db, auth_user, project, activity, mode=BYPASS_MODE)

    answer = await StartChildSessionsTool().execute(PARAMS, context)

    assert (answer["state"], answer["reason"]) == ("denied", "session_not_found")
    assert await children_of(db, activity.id) == []
