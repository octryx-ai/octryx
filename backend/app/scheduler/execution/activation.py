"""Keep at most one active execution per task in a worker."""

import asyncio

from app.scheduler.dispatch.completion import defer_attempt


def track_running_run(scheduler, task_id: str, task_run_id: str) -> None:
    running_runs = getattr(scheduler, "_running_task_run_ids", None)
    if isinstance(running_runs, dict):
        running_runs[task_id] = task_run_id


async def activate(db, scheduler, task_id, claim, settled) -> bool:
    if task_id in scheduler._active_task_ids:
        if claim and scheduler._active_claims.get(task_id) != claim:
            try:
                if await defer_attempt(db, claim, task_id):
                    await scheduler._sync_redis_queue_backend()
            except Exception:  # the claim must not outlive this call, whatever failed
                if not await settled(db, None):
                    raise
        return False
    scheduler._active_task_ids.add(task_id)
    if claim:
        scheduler._active_claims[task_id] = claim
        track_running_run(scheduler, task_id, claim.run_id)
    current = asyncio.current_task()
    if current:
        scheduler._running_futures[task_id] = current
    return True
