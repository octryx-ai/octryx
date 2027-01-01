"""The task fields and steps a design trace sync schedule is made of."""

from __future__ import annotations

import json
from typing import Any

from app.tool_contracts.capability_requirements import CAPABILITY_CHANGE, DECLARED_CAPABILITY_KEY

from ...models import TaskStep
from ...models.project.task import TASK_DEFINITION_BINDING

SYNC_TOOL_NAME = "run_design_trace_sync_workflow"
WORKFLOW_ID_KEY = "design_trace_sync_workflow_id"
SOURCE_KIND_KEY = "design_trace_sync_source_kind"
SYNC_STEP_NAME_PREFIX = "Run "

SYNC_TASK_FIELDS: dict[str, Any] = {
    "task_type": "agent_run",
    "agent_type": "documentation",
    "max_concurrent_agents": 1,
    # The sync runs its own fetch/output step pipeline.
    "dispatch_binding": TASK_DEFINITION_BINDING,
}


def sync_task_config(*, workflow_id: str, source_kind: Any) -> dict[str, Any]:
    return {
        WORKFLOW_ID_KEY: workflow_id,
        SOURCE_KIND_KEY: source_kind,
        "design_trace_sync_auto_created": True,
        # The sync tool writes trace links, so the schedule declares the class that tool needs.
        DECLARED_CAPABILITY_KEY: CAPABILITY_CHANGE,
    }


def sync_task_steps(
    *, task_id: str, project_id: str, workflow_id: str, workflow_name: str, limit_per_repository: int
) -> list[TaskStep]:
    params = {"project_id": project_id, "workflow_id": workflow_id, "limit_per_repository": limit_per_repository}
    return [
        TaskStep(
            task_id=task_id,
            position=1,
            name=f"{SYNC_STEP_NAME_PREFIX}{workflow_name}",
            step_type="connector_fetch",
            connector="system",
            connector_action=SYNC_TOOL_NAME,
            connector_params_json=json.dumps(params),
            instructions="Execute the configured design trace sync workflow and collect created links or suggestions.",
            is_enabled=True,
        ),
        TaskStep(
            task_id=task_id,
            position=2,
            name="Summarize trace sync result",
            step_type="output",
            instructions=(
                "Summarize the workflow result, including candidate count, created count, repositories scanned, "
                "and whether the workflow was in suggest or auto-link mode."
            ),
            is_enabled=True,
        ),
    ]


__all__ = [
    "SOURCE_KIND_KEY",
    "SYNC_STEP_NAME_PREFIX",
    "SYNC_TASK_FIELDS",
    "SYNC_TOOL_NAME",
    "WORKFLOW_ID_KEY",
    "sync_task_config",
    "sync_task_steps",
]
