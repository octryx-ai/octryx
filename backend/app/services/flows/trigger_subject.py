"""A flow's rest on the item it started on, until its own write-back has come back, and the breaker that pauses a flow
that keeps starting on one item."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import (
    AuditLog,
    Task,
    TaskRun,
    TriggerDelivery,
    TriggerEvent,
    WorkflowRun,
    WorkflowRunEvent,
    WorkItem,
    WorkItemSyncRun,
)
from ...time_utils import utc_now

STARTED, STARTING = "started", "starting"
FINISHED_TASK_RUN = ("success", "error", "skipped")
SUBJECT_REST_MINUTES = 30
LOOP_STARTS, LOOP_HOURS, MAX_LOOP_STARTS = 3, 24, 100
POSSIBLE_TRIGGER_LOOP = "possible_trigger_loop"


async def _starts_on(db: AsyncSession, task: Task, event: TriggerEvent) -> list[Any]:
    return (await db.execute(select(TriggerDelivery.state, TriggerDelivery.task_run_id, TriggerDelivery.created_at,
                                    TaskRun.status, TaskRun.completed_at).join(
        TriggerEvent, TriggerEvent.id == TriggerDelivery.event_id).outerjoin(
        TaskRun, TaskRun.id == TriggerDelivery.task_run_id).where(
        TriggerDelivery.task_id == task.id, TriggerDelivery.state.in_((STARTED, STARTING)),
        TriggerEvent.subject_kind == event.subject_kind, TriggerEvent.subject_id == event.subject_id,
        TriggerEvent.id != event.id))).all()


async def _run_of(db: AsyncSession, task: Task, task_run_id: str) -> WorkflowRun | None:
    from ..workflow_runs.automation import EVENT_STARTED_BY_ACTION

    detail = WorkflowRunEvent.detail
    run_id = (await db.execute(select(WorkflowRunEvent.run_id).where(
        WorkflowRunEvent.kind == EVENT_STARTED_BY_ACTION, detail["task_id"].as_string() == task.id,
        detail["task_run_id"].as_string() == task_run_id).order_by(
        WorkflowRunEvent.created_at.desc()).limit(1))).scalar_one_or_none()
    return await db.get(WorkflowRun, run_id) if run_id else None


async def _ended(db: AsyncSession, task: Task, start: Any) -> datetime | None:
    # When the flow's work on the item ended; None while it goes on. The queued turn only opens the run, which may
    # wait for a reply or an approval, or go on in later phases, long after that turn.
    from app.services.workflow_run_contracts.lifecycle import TERMINAL_STATUSES

    state, task_run_id, created, task_run_status, task_run_done = start
    if state == STARTING or (task_run_status is not None and task_run_status not in FINISHED_TASK_RUN):
        return None
    run = await _run_of(db, task, task_run_id) if task_run_id else None
    if run is not None:
        return (run.completed_at or run.updated_at) if run.status in TERMINAL_STATUSES else None
    return task_run_done or created


async def _echo(db: AsyncSession, event: TriggerEvent, ended: datetime) -> bool:
    # What the flow wrote comes back without a cause, through the next sync of the item: everything that sync brings
    # may be that echo. A source no sync covers names its writes' cause, so a short rest is enough there.
    item = await db.get(WorkItem, event.subject_id) if event.subject_kind == "work_item" else None
    if item is None or not item.sync_config_id:
        return event.created_at < ended + timedelta(minutes=SUBJECT_REST_MINUTES)
    first_sync_done = (await db.execute(select(WorkItemSyncRun.completed_at).where(
        WorkItemSyncRun.sync_config_id == item.sync_config_id, WorkItemSyncRun.status == "completed",
        WorkItemSyncRun.started_at >= ended).order_by(WorkItemSyncRun.started_at).limit(1))).scalar_one_or_none()
    return first_sync_done is None or event.created_at <= first_sync_done


async def subject_busy(db: AsyncSession, task: Task, event: TriggerEvent) -> bool:
    if not event.subject_id:
        return False
    for start in await _starts_on(db, task, event):
        ended = await _ended(db, task, start)
        if ended is None or await _echo(db, event, ended):
            return True
    return False


def loop_threshold(task: Task) -> int:
    value = dict(dict(task.config or {}).get("flow") or {}).get("loop_threshold")
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= LOOP_STARTS else LOOP_STARTS


async def _pause(db: AsyncSession, task: Task, event: TriggerEvent, starts: int) -> None:
    from ..team_notification.service import create_notification

    flow = dict(dict(task.config or {}).get("flow") or {})
    task.is_active = False
    task.config = {**dict(task.config or {}), "flow": {**flow, "paused_reason": POSSIBLE_TRIGGER_LOOP}}
    db.add(AuditLog(user_id=task.owner_id, action="flow_trigger.loop_paused", resource_type="flow",
                    resource_id=task.id, project_id=task.project_id,
                    details={"event_id": event.id, "subject": {"kind": event.subject_kind, "id": event.subject_id},
                             "starts": starts, "hours": LOOP_HOURS, "threshold": loop_threshold(task)}))
    await create_notification(
        db, user_id=task.owner_id, notification_type="flow_paused", project_id=task.project_id,
        title=f"Flow paused: {task.name}"[:200],
        body=(f"It started {starts} times in {LOOP_HOURS} hours on the same item ({event.subject_id}) and would have "
              "started again: it may be changing what starts it. Resume it once it no longer does."),
        link=f"/chat?area=work&work_view=flows&flow_id={task.id}")


async def loop_tripped(db: AsyncSession, task: Task, event: TriggerEvent) -> bool:
    # Not a cap: other items start the flow as often as they change. Only a flow starting again and again on one
    # item, which no other guard caught, is paused for its author to look at.
    if not event.subject_id:
        return False
    starts = int(await db.scalar(select(func.count()).select_from(TriggerDelivery).join(
        TriggerEvent, TriggerEvent.id == TriggerDelivery.event_id).where(
        TriggerDelivery.task_id == task.id, TriggerDelivery.state == STARTED,
        TriggerDelivery.created_at >= utc_now() - timedelta(hours=LOOP_HOURS),
        TriggerEvent.subject_kind == event.subject_kind, TriggerEvent.subject_id == event.subject_id,
        TriggerEvent.id != event.id)) or 0)
    if starts < loop_threshold(task):
        return False
    await _pause(db, task, event, starts)
    return True


__all__ = ["LOOP_HOURS", "LOOP_STARTS", "MAX_LOOP_STARTS", "POSSIBLE_TRIGGER_LOOP", "SUBJECT_REST_MINUTES",
           "loop_threshold", "loop_tripped", "subject_busy"]
