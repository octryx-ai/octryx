"""Why an Action could not be queued, for everyone who starts one."""

from __future__ import annotations

TASK_NOT_FOUND = "not_found"
TASK_INACTIVE = "inactive"
TASK_WORKSPACE_REQUIRED = "workspace_required"  # no worker pool, queue or run without the Action's Workspace
_NOT_RUNNABLE_MESSAGES = {
    TASK_WORKSPACE_REQUIRED: "Task {task_id} has no Workspace; choose the Workspace this Action runs in",
}


class TaskNotRunnableError(ValueError):
    def __init__(self, task_id: str, reason: str) -> None:
        self.task_id = task_id
        self.reason = reason
        super().__init__(_NOT_RUNNABLE_MESSAGES.get(reason, "Task {task_id} not found or inactive")
                         .format(task_id=task_id))


__all__ = ["TASK_INACTIVE", "TASK_NOT_FOUND", "TASK_WORKSPACE_REQUIRED", "TaskNotRunnableError"]
