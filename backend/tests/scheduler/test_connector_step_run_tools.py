"""A connector step and a flow's free tool step reach the run tools through the host's port, under the rights of the
task's owner or the run's requester. Every call goes through the real registry dispatch."""

from __future__ import annotations

import uuid
from dataclasses import replace
from unittest.mock import AsyncMock

import pytest

from app.models import Project, User, WorkflowRun
from app.runtime_lifecycle import get_platform_runtime
from app.scheduler.execution._step_connector_execution import execute_connector_action
from app.services.mcp_parity_dispatch import SESSION_RUN_TOOLS
from app.services.workflow_runs.platform.dispatch import dispatch_tool
from app.tool_contracts.session_run_tools import SessionRunTools
from app.tools.session_platform_tools import RUN_TOOLS_MISSING
from tests.phased_workflow_fixtures import admin_user, run_workspace
from tests.step_executor_support import make_step, make_task, make_task_run


async def _workspace_with_run(db) -> tuple[str, WorkflowRun]:
    admin = await admin_user(db)
    workspace_id = await run_workspace(db, admin)
    run = WorkflowRun(project_id=workspace_id, workflow_kind="phased", workflow_key="ticket-delivery",
                      title="Nightly", requested_by=admin.id, status="completed")
    db.add(run)
    await db.commit()
    return workspace_id, run


async def _step(db, action: str, *, owner_id: str, project_id: str | None) -> dict:
    return await execute_connector_action(
        step=make_step(step_type="connector_fetch", connector_action=action), context={}, db=db,
        task=make_task(project_id=project_id, owner_id=owner_id), task_run=make_task_run(),
        render_template_params=lambda params, _context: params)


def _recording_port(monkeypatch) -> AsyncMock:
    called = AsyncMock(return_value={"state": "ok"})
    runtime = get_platform_runtime()
    port = SessionRunTools(from_chat=called, in_session=called)
    monkeypatch.setattr(runtime, "workflow_actions", replace(runtime.workflow_actions, run_tools=port))
    return called


def test_the_host_binds_the_one_run_tool_port():
    assert get_platform_runtime().workflow_actions.run_tools is SESSION_RUN_TOOLS


@pytest.mark.asyncio
async def test_a_connector_step_lists_the_runs_of_its_tasks_workspace(db):
    workspace_id, run = await _workspace_with_run(db)
    _other, foreign = await _workspace_with_run(db)
    result = await _step(db, "product_run_list", owner_id=run.requested_by, project_id=workspace_id)
    assert (result.get("state"), result.get("workspace_id")) == ("ok", workspace_id), result
    listed = {item["id"] for item in result["workflow_runs"]}
    assert run.id in listed and foreign.id not in listed


@pytest.mark.asyncio
async def test_an_owner_outside_the_workspace_reads_nothing(db):
    workspace_id, run = await _workspace_with_run(db)
    name = f"outsider-{uuid.uuid4().hex[:8]}"
    outsider = User(id=str(uuid.uuid4()), username=name, email=f"{name}@example.com", password_hash="x", is_active=True)
    db.add(outsider)
    await db.commit()
    result = await _step(db, "product_run_list", owner_id=outsider.id, project_id=workspace_id)
    assert result.get("state") == "not_found", result
    assert run.id not in str(result)


@pytest.mark.asyncio
async def test_a_task_without_a_workspace_is_asked_to_configure_one(db):
    admin = await admin_user(db)
    result = await _step(db, "product_run_list", owner_id=admin.id, project_id=None)
    assert result.get("state") == "needs_configuration", result
    assert result.get("reason") != RUN_TOOLS_MISSING["reason"]


@pytest.mark.asyncio
async def test_a_step_follows_no_run_so_the_real_handler_refuses_an_action(db):
    workspace_id, run = await _workspace_with_run(db)
    result = await _step(db, "workflow_action_request", owner_id=run.requested_by, project_id=workspace_id)
    assert result.get("state") not in (None, "ok"), result
    assert result.get("reason") != RUN_TOOLS_MISSING["reason"]


@pytest.mark.asyncio
async def test_a_workspace_deny_rule_still_refuses_the_step(db, monkeypatch):
    workspace_id, run = await _workspace_with_run(db)
    project = await db.get(Project, workspace_id)
    project.config = {**dict(project.config or {}), "tool_policy": {"denylist": ["product_run_list"]}}
    await db.commit()
    called = _recording_port(monkeypatch)
    result = await _step(db, "product_run_list", owner_id=run.requested_by, project_id=workspace_id)
    assert result.get("error"), result
    called.assert_not_awaited()


@pytest.mark.asyncio
async def test_a_flows_free_tool_step_lists_the_runs_of_its_workspace(db):
    _workspace_id, run = await _workspace_with_run(db)
    outcome = await dispatch_tool(db, run, "product_run_list", {}, capability_class="read_only", typed_action=False)
    assert outcome.ok, outcome
    assert run.id in {item["id"] for item in outcome.result["workflow_runs"]}
