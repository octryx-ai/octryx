"""Save-time validation of explicit agent or workflow Action dispatch, for every writer of an Action."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from ....models.project.task import DISPATCH_BINDINGS, TASK_DEFINITION_BINDING, WORKFLOW_RUN_BINDING
from ....scheduler.dispatch.workflow_run_binding import require_workflow_bound_state
from ....scheduler.execution.action_admission import admit_agent_turn
from ...action_run_contracts.admission import ActionAdmissionError
from ...action_run_contracts.agent_binding import (
    BINDING_INVALID,
    BINDING_MESSAGES,
    BINDING_STEPS_ENABLED,
    binding_defect,
)
from ...agent_definition_execution_outcomes import AgentDefinitionExecutionError

FIELD = "dispatch_binding"


def _refuse(code: str, message: str, **typed: str) -> HTTPException:
    return HTTPException(status_code=422, detail={"message": message, "code": code, "field": FIELD, **typed})


def _supported(value: Any) -> str:
    if isinstance(value, str) and value in DISPATCH_BINDINGS:
        return value
    raise _refuse(BINDING_INVALID, BINDING_MESSAGES[BINDING_INVALID])


async def _require_workflow_state(db: AsyncSession, effective: SimpleNamespace, *, has_enabled_steps: bool) -> None:
    try:
        await require_workflow_bound_state(db, effective, has_steps=has_enabled_steps)
    except ActionAdmissionError as exc:
        refusal = exc.as_metadata()
        raise _refuse(refusal.pop("code"), refusal.pop("message"), **refusal) from None


async def _require_agent_state(db: AsyncSession, effective: SimpleNamespace, *, has_enabled_steps: bool) -> None:
    defect = binding_defect(
        task_type=effective.task_type, config=effective.config, has_enabled_steps=has_enabled_steps)
    if defect is not None:
        raise _refuse(defect, BINDING_MESSAGES[defect])
    try:
        await admit_agent_turn(db, effective)
    except ActionAdmissionError as exc:
        raise _refuse(exc.code, exc.as_metadata()["message"]) from None
    except AgentDefinitionExecutionError as exc:
        raise _refuse(exc.code, "The selected agent cannot run in this state.") from None


async def require_dispatch(
    db: AsyncSession,
    *,
    binding: Any,
    task_type: Any,
    config: Any,
    owner_id: str,
    project_id: str | None,
    has_enabled_steps: bool,
) -> str:
    value = _supported(binding)
    if value == TASK_DEFINITION_BINDING:
        return value
    effective = SimpleNamespace(task_type=task_type, config=config, owner_id=owner_id, project_id=project_id)
    require_state = _require_workflow_state if value == WORKFLOW_RUN_BINDING else _require_agent_state
    await require_state(db, effective, has_enabled_steps=has_enabled_steps)
    return value


def require_step_allowed(*, binding: str | None, enabled: bool) -> None:
    if binding != TASK_DEFINITION_BINDING and enabled:
        raise _refuse(BINDING_STEPS_ENABLED, BINDING_MESSAGES[BINDING_STEPS_ENABLED])


__all__ = ["require_dispatch", "require_step_allowed"]
