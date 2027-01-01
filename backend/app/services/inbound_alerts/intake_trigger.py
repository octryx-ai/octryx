"""An inbound webhook bound to a Work intake's sync task triggers that intake's sync."""

from __future__ import annotations

import uuid
from collections.abc import Callable, Collection
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ...models import Task, WorkItemSyncConfig
from ...models.integration.webhook import Webhook, WebhookEvent
from ...time_utils import utc_now

OUTCOME_INTAKE_SYNC = "intake_sync"
OUTCOME_INTAKE_NOT_ENABLED = "intake_not_enabled"


# The task types of the installed Work intakes, asked per call: an intake source can be registered later.
IntakeTaskTypes = Callable[[], Collection[str]]


def is_intake_task(task: Task | None, task_types: IntakeTaskTypes) -> bool:
    return task is not None and task.task_type in task_types()


async def trigger_intake_sync(db: AsyncSession, webhook: Webhook, task: Task, scheduler: Any, *, is_test: bool,
                              signature_method: str | None) -> dict[str, Any]:
    row = await db.get(WorkItemSyncConfig, str((task.config or {}).get("sync_config_id") or ""))
    enabled = row is not None and bool(row.is_active) and row.project_id == webhook.project_id
    outcome = OUTCOME_INTAKE_SYNC if enabled and not is_test else OUTCOME_INTAKE_NOT_ENABLED if not enabled \
        else "test"
    event = WebhookEvent(id=str(uuid.uuid4()), webhook_id=webhook.id, status="processed", outcome=outcome,
                         raw_payload=None, parsed_message={
                             OUTCOME_INTAKE_SYNC: "Intake sync started",
                             OUTCOME_INTAKE_NOT_ENABLED: "The intake is not enabled; nothing ran",
                         }.get(outcome, "Test call: the intake sync was not started"),
                         is_test=is_test, processed_at=utc_now())
    db.add(event)
    await db.commit()
    result: dict[str, Any] = {"accepted": True, "event_id": event.id, "outcome": outcome,
                              "message": event.parsed_message, "signature": signature_method, "task_run_id": None}
    if outcome != OUTCOME_INTAKE_SYNC:
        return result
    queued = await scheduler.run_task_now(task.id, trigger_type="webhook", trigger_id=webhook.id,
                                          started_by=webhook.owner_id, allow_inactive=True)
    event.task_run_id = str(queued.get("task_run_id") or "") or None
    await db.commit()
    return {**result, "task_run_id": event.task_run_id, "intake_id": row.id}


__all__ = ["OUTCOME_INTAKE_NOT_ENABLED", "OUTCOME_INTAKE_SYNC", "IntakeTaskTypes", "is_intake_task",
           "trigger_intake_sync"]
