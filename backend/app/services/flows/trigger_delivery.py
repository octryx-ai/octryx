"""One trigger event to the flows whose When it matches: one delivery per flow, started as the flow's Action, refused or
skipped with the reason, or waiting for its quiet window; each is visible on the flow and audited."""

from __future__ import annotations

import uuid
from datetime import timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import AuditLog, Task, TriggerDelivery, TriggerEvent
from ...models.project.task import WORKFLOW_RUN_BINDING
from ...time_utils import utc_now
from . import trigger_chain
from .trigger_match import matches, when_of
from .trigger_subject import POSSIBLE_TRIGGER_LOOP, SUBJECT_REST_MINUTES, loop_tripped, subject_busy
from .trigger_when import running_definition, unseen_post_from_start

STARTED, REFUSED, SKIPPED, WAITING, STARTING = "started", "refused", "skipped", "waiting", "starting"
MAX_EVENTS_PER_START = 50


def event_view(event: TriggerEvent) -> dict[str, Any]:
    return {"id": event.id, "type": event.type, "source": event.source,
            "subject": {"kind": event.subject_kind, "id": event.subject_id}, "data": dict(event.data or {}),
            "external": bool(event.external), "classification": event.classification,
            "occurred_at": event.occurred_at.isoformat() if event.occurred_at else None}


async def _flows(db: AsyncSession, workspace_id: str, bound: str | None) -> list[Task]:
    from ..flow_access.dispatch_guard import is_flow

    rows = (await db.execute(select(Task).where(Task.project_id == workspace_id,
                                                Task.dispatch_binding == WORKFLOW_RUN_BINDING))).scalars()
    return [task for task in rows if is_flow(task) and (when_of(task) or task.id == bound)]




async def _over_cap(db: AsyncSession, task: Task) -> bool:
    cap = dict(dict(task.config or {}).get("flow") or {}).get("max_starts_per_hour")
    if not isinstance(cap, int) or cap <= 0:
        return False
    started = await db.scalar(select(func.count()).select_from(TriggerDelivery).where(
        TriggerDelivery.task_id == task.id, TriggerDelivery.state == STARTED,
        TriggerDelivery.created_at >= utc_now() - timedelta(hours=1)))
    return int(started or 0) >= cap


async def refusal(db: AsyncSession, task: Task, event: TriggerEvent, *, deciding: bool = True,
                  ) -> tuple[str, str] | None:
    # (state, reason) when this flow does not start on this event; None when it may. A quiet-window start checks the
    # flow again (deciding=False): what the event was is settled, the flow may have changed since.
    from ..flow_access.dispatch_guard import FlowAuthorUnavailableError, refuse_unauthored_flow
    from .trigger_watchers import watcher_refusal
    from .trigger_webhook_flow import webhook_refusal
    from .views import flow_key

    if deciding and event.bulk:
        return SKIPPED, "part of a sync burst (an initial import): no flow starts on it"
    chained = trigger_chain.refused(flow_key(task), await trigger_chain.event_chain(db, [event]))
    if chained:
        return REFUSED, chained
    if deciding and await subject_busy(db, task, event):
        return SKIPPED, "this flow is still working on that item, or what it wrote there has not come back yet"
    if not task.is_active:
        return REFUSED, "the flow is paused"
    if event.external and unseen_post_from_start(await running_definition(db, task)):
        return REFUSED, "the change comes from outside and the flow would post it without an approval"
    if await _over_cap(db, task):
        return REFUSED, "the flow reached the starts per hour its Workspace admin allows"
    limited = await webhook_refusal(db, event) or await watcher_refusal(db, event)
    if limited:
        return REFUSED, limited
    try:
        await refuse_unauthored_flow(db, task)
    except FlowAuthorUnavailableError as unavailable:
        return REFUSED, f"the flow's author can no longer run it ({unavailable})"
    if await loop_tripped(db, task, event):
        return REFUSED, f"{POSSIBLE_TRIGGER_LOOP}: the flow kept starting on that item and is paused"
    return None


def audit(db: AsyncSession, task: Task, delivery: TriggerDelivery, event_type: str) -> None:
    db.add(AuditLog(user_id=task.owner_id, action=f"flow_trigger.{delivery.state}", resource_type="flow",
                    resource_id=task.id, project_id=task.project_id,
                    details={"event_id": delivery.event_id, "type": event_type, "reason": delivery.reason,
                             "task_run_id": delivery.task_run_id,
                             **({"code": POSSIBLE_TRIGGER_LOOP} if str(delivery.reason or "").startswith(
                                 POSSIBLE_TRIGGER_LOOP) else {}),
                             **({"code": trigger_chain.CODE} if str(delivery.reason or "").startswith(
                                 trigger_chain.PREFIX) else {})}))


async def _claim(db: AsyncSession, task: Task, event: TriggerEvent, state: str, reason: str | None,
                 ) -> TriggerDelivery | None:
    # The delivery row is the one-start-per-event guard: a second dispatcher holding the same event stops here,
    # without a rollback that would expire what this pass holds.
    if db.get_bind().dialect.name == "postgresql":
        from sqlalchemy.dialects.postgresql import insert
    else:
        from sqlalchemy.dialects.sqlite import insert
    now = utc_now()
    claimed = (await db.execute(insert(TriggerDelivery.__table__).values(
        id=str(uuid.uuid4()), project_id=task.project_id, event_id=event.id, task_id=task.id, state=state,
        reason=reason, created_at=now, updated_at=now).on_conflict_do_nothing(
        index_elements=["task_id", "event_id"]).returning(TriggerDelivery.__table__.c.id))).scalar_one_or_none()
    await db.commit()
    return await db.get(TriggerDelivery, claimed) if claimed else None


async def start_flow(db: AsyncSession, task: Task, events: list[TriggerEvent], scheduler: Any) -> tuple[str, str]:
    # (task_run_id, "") when queued, ("", reason) when the scheduler refused it.
    from ...scheduler.dispatch.backend import TaskNotRunnableError

    payload = {"trigger": {"events": [event_view(event) for event in events],
                           "chain": await trigger_chain.event_chain(db, events)}}
    try:
        queued = await scheduler.run_task_now(task.id, trigger_type="event", trigger_id=events[-1].id,
                                              run_input=payload)
    except TaskNotRunnableError as refused:
        return "", f"the flow could not be queued ({refused.reason})"
    return str(dict(queued or {}).get("task_run_id") or ""), ""


async def deliver_event(db: AsyncSession, event: TriggerEvent, scheduler: Any) -> list[TriggerDelivery]:
    from .trigger_webhook_flow import note_webhook_delivery, webhook_flow

    # A webhook bound to the flow's Action binds its admitted calls too; one delivery per flow either way.
    bound = await webhook_flow(db, event)
    delivered = []
    for task in await _flows(db, event.project_id, bound):
        binding = next((item for item in when_of(task) if matches(item, event)), None) or (
            {"type": event.type} if task.id == bound else None)
        if binding is None or event.audience not in (None, task.owner_id):
            continue
        refused = await refusal(db, task, event)
        waits = refused is None and int(binding.get("quiet_minutes") or 0) > 0
        state, reason = refused or ((WAITING, f"waits {binding['quiet_minutes']} quiet minutes") if waits
                                    else (STARTING, None))
        delivery = await _claim(db, task, event, state, reason)
        if delivery is None:
            continue
        if state == STARTING:
            run_id, problem = await start_flow(db, task, [event], scheduler)
            delivery.state, delivery.reason, delivery.task_run_id = (STARTED, None, run_id) if run_id else (
                REFUSED, problem, None)
        audit(db, task, delivery, event.type)
        await note_webhook_delivery(db, event, task, delivery)
        await db.commit()
        delivered.append(delivery)
    return delivered


__all__ = ["MAX_EVENTS_PER_START", "REFUSED", "SKIPPED", "STARTED", "STARTING", "SUBJECT_REST_MINUTES", "WAITING",
           "audit", "deliver_event", "event_view", "refusal", "start_flow"]
