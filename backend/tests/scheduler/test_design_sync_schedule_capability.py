"""Test sync schedules with real step execution and permission checks, replacing only the SCM fetch."""

from __future__ import annotations

import json
import uuid

import pytest
from sqlalchemy import select, update

import app.services.design_delivery_sync.service as sync_service
from app import runtime_lifecycle
from app.models import Project, Task, TaskRun, TaskStep
from app.scheduler.execution.step_executor import StepExecutor
from app.services.admin.project.admin_project_quality_design import (
    create_project_design_trace_sync_workflow_task_instance,
)
from app.services.admin.task.task_structure import update_task_step
from app.services.code_intelligence.repository import create_code_repository
from app.services.design_artifact.crud import create_design_artifact, list_design_trace_links
from tests.phased_workflow_fixtures import admin_user
from tests.step_executor_support import make_scheduler

pytestmark = pytest.mark.asyncio
DECLARED = "capability_class"


class _Registration:
    def request_reconcile(self) -> None:
        return None


async def _one_release(db, *, owner, repo, limit):
    return [{"external_id": "release-77", "title": "Checkout validation", "body": "Implements checkout validation.",
             "state": "completed", "url": f"https://github.com/{owner}/{repo}/releases/tag/v1", "tag_name": "v1",
             "number": 1, "provider": "github", "repository_name": f"{owner}/{repo}", "object_kind": "release"}]


@pytest.fixture
async def project(db, monkeypatch) -> Project:
    monkeypatch.setattr(runtime_lifecycle, "get_task_scheduler", _Registration)
    monkeypatch.setattr(sync_service, "fetch_github_releases", _one_release)
    row = (await db.execute(select(Project).where(Project.name == "demo"))).scalar_one()
    await create_design_artifact(db, project_id=row.id, payload={
        "artifact_kind": "prd", "title": "Checkout validation", "status": "approved",
        "summary": "Implement checkout validation", "content_markdown": "## Scope"})
    await create_code_repository(db, {
        "project_id": row.id, "name": "demo-repo", "repo_root": "/tmp/demo-repo", "provider": "github",
        "remote_url": "https://github.com/example/demo-repo.git", "default_branch": "main",
        "index_backend": "ripgrep", "semantic_backend": "regex", "structure_backend": "regex",
        "graph_backend": "disabled", "is_active": True})
    return row


async def _created(db, project) -> Task:
    admin = await admin_user(db)
    created = await create_project_design_trace_sync_workflow_task_instance(
        db, project_id=project.id, workflow_id="releases", user_id=admin.id,
        payload={"cron_expression": "0 * * * *", "limit_per_repository": 12})
    return await db.get(Task, created["task"]["id"])


async def _legacy(db, project, **config) -> Task:
    # The row the factory stored before it declared a class, with config added on top.
    task = await _created(db, project)
    task.config = {key: value for key, value in task.config.items() if key != DECLARED} | config
    await db.commit()
    return task


async def _steps(db, task) -> list[TaskStep]:
    query = select(TaskStep).where(TaskStep.task_id == task.id).order_by(TaskStep.position)
    return list((await db.execute(query)).scalars())


async def _run_sync_step(db, task) -> dict:
    run = TaskRun(id=str(uuid.uuid4()), task_id=task.id, started_by=task.owner_id, status="running")
    db.add(run)
    await db.commit()
    context = await StepExecutor(make_scheduler()).execute(db, task, run)
    return context["steps"]["1"]


async def _links(db, project) -> int:
    return len(await list_design_trace_links(db, project_id=project.id))


async def _stored_config(db, task) -> dict:
    return (await db.execute(select(Task.config).where(Task.id == task.id))).scalar_one()


async def _assert_refused(db, project, task) -> None:
    before = await _stored_config(db, task)
    result = await _run_sync_step(db, task)
    assert result.status == "error"
    refusal = result.output["capability_refusal"]
    assert (refusal["run_capability"], refusal["required_capability"]) == ("read_only", "change")
    assert await _stored_config(db, task) == before, "nothing is raised"
    assert await _links(db, project) == 0, "nothing is written"


async def test_a_new_schedule_declares_change_and_its_step_links_the_release(db, project):
    task = await _created(db, project)
    assert task.config[DECLARED] == "change"
    result = await _run_sync_step(db, task)
    assert (result.status, result.output["created_count"]) == ("success", 1), result.error
    assert await _links(db, project) == 1


async def test_an_untouched_older_schedule_adopts_change_once(db, project):
    task = await _legacy(db, project)
    before = await _stored_config(db, task)
    first = await _run_sync_step(db, task)
    assert (first.status, first.output["created_count"]) == ("success", 1), first.error
    adopted = await _stored_config(db, task)
    assert adopted == {**before, DECLARED: "change"}

    second = await _run_sync_step(db, task)
    assert (second.status, second.output["created_count"]) == ("success", 0)
    assert await _stored_config(db, task) == adopted
    assert await _links(db, project) == 1


@pytest.mark.parametrize("config", [
    {DECLARED: "read_only"},
    {DECLARED: ""},
    {DECLARED: None},
    {"design_trace_sync_auto_created": False},
    {"design_trace_sync_auto_created": 1},
    {"design_trace_sync_workflow_id": "checkpoints"},
    {"note": "changed by an admin"},
])
async def test_a_declared_or_changed_config_is_never_raised(db, project, config):
    await _assert_refused(db, project, await _legacy(db, project, **config))


@pytest.mark.parametrize("field, value", [
    ("agent_type", "diagnosis"), ("max_concurrent_agents", 2), ("schedule", "0 5 * * *"),
])
async def test_a_changed_task_is_never_raised(db, project, field, value):
    task = await _legacy(db, project)
    setattr(task, field, value)
    await db.commit()
    await _assert_refused(db, project, task)


@pytest.mark.parametrize("position, field, value", [
    (1, "instructions", "Something else."),
    (1, "allowed_tools_json", json.dumps(["knowledge_search"])),
    (1, "connector_params_json", json.dumps({"workflow_id": "releases"})),
    (2, "is_enabled", False),
    (2, "connector_action", "knowledge_search"),
])
async def test_a_changed_step_is_never_raised(db, project, position, field, value):
    task = await _legacy(db, project)
    setattr((await _steps(db, task))[position - 1], field, value)
    await db.commit()
    await _assert_refused(db, project, task)


async def test_an_added_step_is_never_raised(db, project):
    task = await _legacy(db, project)
    db.add(TaskStep(task_id=task.id, position=3, name="Extra", step_type="analysis", is_enabled=False))
    await db.commit()
    await _assert_refused(db, project, task)


async def test_a_removed_step_is_never_raised(db, project):
    task = await _legacy(db, project)
    await db.delete((await _steps(db, task))[1])
    await db.commit()
    await _assert_refused(db, project, task)


async def test_a_restriction_saved_after_the_run_loaded_the_task_wins(db, project):
    task = await _legacy(db, project)
    restricted = {**task.config, DECLARED: "read_only"}
    # Written past the loaded object, as another session's commit would be.
    await db.execute(update(Task).where(Task.id == task.id).values(config=restricted),
                     execution_options={"synchronize_session": False})
    await db.commit()
    assert DECLARED not in task.config
    await _assert_refused(db, project, task)
    assert await _stored_config(db, task) == restricted


async def test_a_recorded_step_edit_is_never_raised_even_when_the_values_still_fit(db, project):
    task = await _legacy(db, project)
    step = (await _steps(db, task))[1]
    await update_task_step(db, task_id=task.id, step_id=step.id, payload={"name": step.name})
    await _assert_refused(db, project, task)


async def test_a_manual_task_with_the_same_step_is_never_raised(db, project):
    task = await _legacy(db, project)
    task.config = {}
    await db.commit()
    await _assert_refused(db, project, task)


@pytest.mark.parametrize("make", [_created, _legacy])
async def test_a_read_only_workspace_still_refuses_the_step(db, project, make):
    task = await make(db, project)
    project.config = {**(project.config or {}), "tool_policy": {"mode": "read_only"}}
    await db.commit()
    before = await _stored_config(db, task)
    result = await _run_sync_step(db, task)
    assert result.status == "error" and result.output["policy_decision"]["allowed"] is False
    assert await _stored_config(db, task) == before
    assert await _links(db, project) == 0
