"""Check an Action's explicit dispatch binding again right before it runs."""

from __future__ import annotations

from typing import Any

from ...models.project.task import (
    AGENT_DEFINITION_BINDING,
    DISPATCH_BINDINGS,
    TASK_DEFINITION_BINDING,
    WORKFLOW_RUN_BINDING,
)
from ...services.action_run_contracts.agent_binding import (
    BINDING_INVALID,
    DispatchBindingError,
    binding_defect,
    has_enabled_steps,
)


def is_agent_definition_bound(task: Any) -> bool:
    return getattr(task, "dispatch_binding", None) == AGENT_DEFINITION_BINDING


async def require_bound_task_runnable(db: Any, task: Any) -> None:
    binding = getattr(task, "dispatch_binding", None)
    if binding not in DISPATCH_BINDINGS:
        raise DispatchBindingError(BINDING_INVALID)
    if binding == TASK_DEFINITION_BINDING:
        return
    if binding == WORKFLOW_RUN_BINDING:
        from ...services.flow_access.dispatch_guard import refuse_unauthored_flow
        from .workflow_run_binding import require_workflow_bound_state

        await refuse_unauthored_flow(db, task)  # a flow pauses with its reason when its author may no longer run it
        await require_workflow_bound_state(db, task, has_steps=await has_enabled_steps(db, task.id))
        return
    defect = binding_defect(
        task_type=task.task_type, config=task.config, has_enabled_steps=await has_enabled_steps(db, task.id)
    )
    if defect is not None:
        raise DispatchBindingError(defect)


__all__ = ["is_agent_definition_bound", "require_bound_task_runnable"]
