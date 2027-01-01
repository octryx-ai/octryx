"""Worker slot accounting for completed, cancelled and returned assignments."""

from .worker import WorkerRuntimeState


def return_slot(runtime: WorkerRuntimeState) -> None:
    runtime.active_tasks_count = max(0, runtime.active_tasks_count - 1)
    runtime.available_slots = max(0, runtime.max_parallel_tasks - runtime.active_tasks_count)
    if runtime.active_tasks_count == 0:
        runtime.current_priority = "idle"
