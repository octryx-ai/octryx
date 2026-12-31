"""Only an unchanged factory schedule may adopt the sync capability when it has no explicit declaration."""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.tool_contracts.capability_requirements import DECLARED_CAPABILITY_KEY

from ...models import Project, Task, TaskStep
from ...models.runtime.entity_version import EntityVersion
from ..tool_access_policy import tool_is_allowed_by_project_policy
from ..tool_access_policy_config import project_enforces_read_only_tools
from .schedule_definition import (
    SOURCE_KIND_KEY,
    SYNC_STEP_NAME_PREFIX,
    SYNC_TASK_FIELDS,
    SYNC_TOOL_NAME,
    WORKFLOW_ID_KEY,
    sync_task_config,
    sync_task_steps,
)

logger = logging.getLogger(__name__)

_ROW_FIELDS = frozenset({"id", "created_at", "updated_at"})
_STEP_FIELDS = tuple(column.key for column in TaskStep.__table__.columns if column.key not in _ROW_FIELDS)


async def adopt_sync_schedule_capability(
    db: AsyncSession,
    task: Task,
    project_config: dict[str, Any],
    *,
    holds_run: Callable[[], Awaitable[bool]] | None = None,
) -> bool:
    # Declare the factory's class on an untouched older schedule; True when this call declared it.
    # ``holds_run`` locks the caller's run and tells whether the caller still executes it.
    if _adopted_config(task) is None or not _workspace_allows_sync(project_config):
        return False
    seen = (task.project_id, task.owner_id)
    # Lock order: the run, then the task, then its steps.
    adopted = (holds_run is None or await holds_run()) and await _declare_on_locked_task(db, task.id, seen)
    await db.commit()  # also releases the rows before the sync talks to the code hosts
    if adopted:
        logger.info("[design_sync] schedule %s now declares %s", task.id, task.config[DECLARED_CAPABILITY_KEY])
    return adopted


async def _declare_on_locked_task(db: AsyncSession, task_id: str, seen: tuple[str, str]) -> bool:
    # Judged again on the locked row, so a concurrent edit of the task is seen, not overwritten.
    locked = await db.execute(
        select(Task).where(Task.id == task_id).with_for_update().execution_options(populate_existing=True)
    )
    current = locked.scalar_one_or_none()
    # The caller's policy and identity belong to the Workspace and owner it saw.
    if current is None or (current.project_id, current.owner_id) != seen:
        return False
    config = _adopted_config(current)
    if config is None or not await _has_generated_steps(db, current):
        return False
    stored = await db.scalar(select(Project.config).where(Project.id == current.project_id))
    if not _workspace_allows_sync(stored or {}):
        return False
    current.config = config
    return True


def _workspace_allows_sync(project_config: dict[str, Any]) -> bool:
    return not project_enforces_read_only_tools(project_config) and tool_is_allowed_by_project_policy(
        SYNC_TOOL_NAME, project_config
    )


def _adopted_config(task: Task) -> dict[str, Any] | None:
    # The config with the declaration added, or None when the task is not the one the factory stored.
    config = task.config if isinstance(task.config, dict) else {}
    workflow_id = config.get(WORKFLOW_ID_KEY)
    if not task.project_id or not isinstance(workflow_id, str) or not workflow_id:
        return None
    declared = sync_task_config(workflow_id=workflow_id, source_kind=config.get(SOURCE_KIND_KEY))
    generated = {key: value for key, value in declared.items() if key != DECLARED_CAPABILITY_KEY}
    # ``1 == True`` in Python: the marker has to be the stored boolean.
    if config != generated or any(type(config[key]) is not type(value) for key, value in generated.items()):
        return None
    if task.schedule or task.default_runtime_selector:
        return None
    if any(getattr(task, field) != value for field, value in SYNC_TASK_FIELDS.items()):
        return None
    return declared


async def _has_generated_steps(db: AsyncSession, task: Task) -> bool:
    columns = [getattr(TaskStep, field) for field in ("id", *_STEP_FIELDS)]
    # A step another transaction is editing is skipped, so the steps do not match and nothing is adopted. Waiting
    # instead could deadlock with a task deletion, which locks the steps before the task.
    rows = (
        await db.execute(
            select(*columns)
            .where(TaskStep.task_id == task.id)
            .order_by(TaskStep.position)
            .with_for_update(skip_locked=True)
        )
    ).all()
    expected = _expected_steps(task, rows[0]) if rows else None
    if expected is None or [tuple(row)[1:] for row in rows] != expected:
        return False
    # Every authored step edit records a version; the factory records none.
    edited = await db.execute(
        select(EntityVersion.id)
        .where(EntityVersion.entity_type == "task_steps", EntityVersion.entity_id.in_([row.id for row in rows]))
        .limit(1)
    )
    return edited.first() is None


def _expected_steps(task: Task, sync_row: Any) -> list[tuple[Any, ...]] | None:
    # The workflow's name and the limit were chosen at creation; everything else is fixed.
    name = str(sync_row.name or "")
    limit = TaskStep(connector_params_json=sync_row.connector_params_json).connector_params.get("limit_per_repository")
    if not name.startswith(SYNC_STEP_NAME_PREFIX) or type(limit) is not int or not 1 <= limit <= 100:
        return None
    steps = sync_task_steps(
        task_id=task.id,
        project_id=task.project_id,
        workflow_id=task.config[WORKFLOW_ID_KEY],
        workflow_name=name.removeprefix(SYNC_STEP_NAME_PREFIX),
        limit_per_repository=limit,
    )
    return [tuple(_stored_value(step, field) for field in _STEP_FIELDS) for step in steps]


def _stored_value(step: TaskStep, field: str) -> Any:
    value = getattr(step, field)
    default = TaskStep.__table__.columns[field].default
    return default.arg if value is None and default is not None and default.is_scalar else value


__all__ = ["adopt_sync_schedule_capability"]
