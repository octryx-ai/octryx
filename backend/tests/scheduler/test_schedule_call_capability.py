"""Saving a schedule step judges its stored arguments as dispatch does: ``auto_fix`` is a write, not a read."""

from __future__ import annotations

import json
import uuid
from typing import Any

import pytest
from fastapi import HTTPException
from sqlalchemy import select

from app.models import Project, Task, TaskStep
from app.services.admin.task.task_authoring import update_task
from app.services.admin.task.task_structure import create_task_step, update_task_step
from app.services.run_capability.declared import validate_declared_capability_class
from app.services.run_capability.schedule_capability import require_valid_schedule_capability
from tests.phased_workflow_fixtures import admin_user

_LINT = "lint_and_format_workspace"
_READ_ONLY = {"capability_class": "read_only"}
_CHANGE = {"capability_class": "change"}
_CHECKS = ({}, {"auto_fix": False}, {"auto_fix": None})
_WRITES = tuple({"auto_fix": value} for value in (True, "true", "false", "", 1, 0, [], "{{steps.1.output.fix}}"))


def _step(params: dict[str, Any], **fields: Any) -> TaskStep:
    return TaskStep(connector_action=_LINT, connector_params_json=json.dumps(params), **fields)


def _payload(params: dict[str, Any]) -> dict[str, Any]:
    return {"name": "Lint", "connector": "workspace", "connector_action": _LINT, "connector_params": params}


def _assert_exceeded(exc: pytest.ExceptionInfo[HTTPException]) -> None:
    assert exc.value.status_code == 422
    (error,) = exc.value.detail["errors"]
    assert error["code"] == "capability_class_exceeded"
    assert "need 'change'" in error["message"] and _LINT in error["message"]


async def _task(db, config: dict[str, Any]) -> Task:
    project = (await db.execute(select(Project).where(Project.name == "demo"))).scalar_one()
    task = Task(id=str(uuid.uuid4()), name=f"lint-{uuid.uuid4().hex[:6]}", project_id=project.id, task_type="agent_run",
                config=dict(config), owner_id=(await admin_user(db)).id, dispatch_binding="task_definition")
    db.add(task)
    await db.commit()
    return task


async def _stored(db, task_id: str) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    config = (await db.execute(select(Task.config).where(Task.id == task_id))).scalar_one()
    rows = await db.execute(select(TaskStep.connector_params_json).where(TaskStep.task_id == task_id))
    return config, [json.loads(value) for value in rows.scalars()]


@pytest.mark.parametrize("params", _WRITES)
@pytest.mark.parametrize("config", [_READ_ONLY, {}])
def test_a_writing_call_exceeds_a_read_only_schedule(config, params) -> None:
    with pytest.raises(HTTPException) as exc:
        require_valid_schedule_capability(config, [_step(params)])
    _assert_exceeded(exc)


@pytest.mark.parametrize("config, params", [
    *((_READ_ONLY, params) for params in _CHECKS), *((_CHANGE, params) for params in (*_CHECKS, *_WRITES)),
])
def test_a_check_and_a_declared_change_stay_valid(config, params) -> None:
    require_valid_schedule_capability(config, [_step(params)])


def test_each_step_is_judged_by_its_own_arguments() -> None:
    with pytest.raises(HTTPException) as exc:
        require_valid_schedule_capability(_READ_ONLY, [_step({}), _step({"auto_fix": True}), _step({"auto_fix": False})])
    _assert_exceeded(exc)
    # The parameters belong to the connector action; an allowed tool has none until an agent calls it.
    require_valid_schedule_capability(_READ_ONLY, [TaskStep(
        connector_action="knowledge_search", connector_params_json=json.dumps({"auto_fix": True}),
        allowed_tools_json=json.dumps([_LINT]))])


def test_a_call_never_lowers_what_the_name_needs_and_an_unknown_one_is_reported_once() -> None:
    calls = [("create_jira_ticket", {}), ("no_such_tool_xyz", {})]
    errors = validate_declared_capability_class(
        "read_only", tool_names=[name for name, _params in calls], tool_calls=calls, subject="Task")
    assert [error["code"] for error in errors] == ["unknown_tool", "capability_class_exceeded"]
    assert errors[1]["message"].count("create_jira_ticket") == 1


@pytest.mark.asyncio
async def test_a_new_writing_step_is_refused_and_not_stored(db) -> None:
    task_id = (await _task(db, _READ_ONLY)).id
    with pytest.raises(HTTPException) as exc:
        await create_task_step(db, task_id=task_id, payload=_payload({"auto_fix": True}))
    _assert_exceeded(exc)
    await db.rollback()
    assert await _stored(db, task_id) == (_READ_ONLY, [])


@pytest.mark.asyncio
async def test_a_check_step_cannot_be_edited_into_a_write(db) -> None:
    task_id = (await _task(db, _READ_ONLY)).id
    step = await create_task_step(db, task_id=task_id, payload=_payload({"auto_fix": False}))
    with pytest.raises(HTTPException) as exc:
        await update_task_step(db, task_id=task_id, step_id=step["id"],
                               payload={"connector_params": {"auto_fix": True}})
    _assert_exceeded(exc)
    await db.rollback()
    assert await _stored(db, task_id) == (_READ_ONLY, [{"auto_fix": False}])


@pytest.mark.asyncio
@pytest.mark.parametrize("config", [_READ_ONLY, {}])
async def test_a_schedule_with_a_writing_step_cannot_be_restricted_below_it(db, config) -> None:
    task_id = (await _task(db, _CHANGE)).id
    await create_task_step(db, task_id=task_id, payload=_payload({"auto_fix": True}))
    with pytest.raises(HTTPException) as exc:
        await update_task(db, task_id=task_id, payload={"config": config})
    _assert_exceeded(exc)
    await db.rollback()
    assert await _stored(db, task_id) == (_CHANGE, [{"auto_fix": True}])
