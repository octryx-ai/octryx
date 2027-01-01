"""Verify the original alert binding before a read-only turn on a managed runner."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import FailedTaskRun, Session, Task, TaskRun, User, WorkflowRun
from ...models.integration.webhook import Webhook, WebhookEvent
from ...models.security.service_identity import (
    ACCOUNT_TYPE_WEBHOOK_SERVICE,
    has_viewer_binding,
    webhook_service_username,
)
from ..action_run_contracts.inbound_alert import inbound_alert_of
from ..run_capability.schedule_capability import schedule_declared_capability
from ..workflow_run_contracts.run_alert import alert_of
from .access import run_access
from .graph import NODE_PHASE, PhasedNode
from .runtime_target.target import stored_target

REASON_ALERT_TURN_NOT_PERMITTED = "alert_turn_not_permitted"


async def _delivered_attempt(db: AsyncSession, attempt: TaskRun, *, hook_id: str, event_id: str,
                             delivered_run_id: str | None) -> bool:
    # The delivery's own attempt, or the scheduler's retry of it: a finished attempt replaces the one on the delivery.
    if attempt.trigger_type == "webhook":
        return attempt.trigger_id == hook_id and delivered_run_id == attempt.id
    if attempt.trigger_type != "retry" or not attempt.trigger_id:
        return False
    alert = inbound_alert_of(attempt) or {}
    if (alert.get("webhook_id"), alert.get("event_id")) != (hook_id, event_id):
        return False
    failed_run_id = await db.scalar(
        select(TaskRun.id).join(FailedTaskRun, FailedTaskRun.task_run_id == TaskRun.id)
        .where(FailedTaskRun.id == attempt.trigger_id, FailedTaskRun.task_id == attempt.task_id,
               TaskRun.id != attempt.id, TaskRun.task_id == attempt.task_id, TaskRun.started_by == attempt.started_by,
               TaskRun.trigger_type.in_(("webhook", "retry"))))
    return failed_run_id is not None and delivered_run_id in (failed_run_id, attempt.id)


async def may_run_alert_phase(db: AsyncSession, run: WorkflowRun, thread: Session, actor: User,
                              node: PhasedNode, target: dict[str, Any]) -> bool:
    from .automation import action_run_config

    if actor.account_type != ACCOUNT_TYPE_WEBHOOK_SERVICE or not actor.is_active or thread.origin != "scheduler":
        return False
    assigned = stored_target(run) or {}
    if assigned.get("pool") is not True or target.get("profile") != "governed":
        return False
    if any(assigned.get(key) != target.get(key) for key in ("device_id", "folder", "profile")):
        return False
    contract = node.config.get("workflow_contract") or {}
    if node.kind != NODE_PHASE or node.id != run.current_node_id or contract.get("capability_class") != "read_only":
        return False
    alert = alert_of(run) or {}
    hook_id = alert.get("webhook_id")
    if not hook_id or not alert.get("event_id") or actor.username != webhook_service_username(hook_id):
        return False

    # Alert content alone cannot authorize a turn. Recheck the delivery, scheduled session and current owner.
    row = (await db.execute(
        select(Task, TaskRun, WebhookEvent.task_run_id).join(TaskRun, TaskRun.task_id == Task.id)
        .join(Webhook, Webhook.task_id == Task.id)
        .join(WebhookEvent, WebhookEvent.webhook_id == Webhook.id)
        .where(
            Webhook.id == hook_id, Webhook.is_active.is_(True), Webhook.project_id == run.project_id,
            WebhookEvent.id == alert["event_id"], TaskRun.session_id == thread.id, TaskRun.started_by == actor.id,
            Task.is_active.is_(True), Task.project_id == run.project_id, Task.owner_id == run.requested_by,
        ).execution_options(populate_existing=True)
    )).first()
    if row is None:
        return False
    task, attempt, delivered_run_id = row
    if not await _delivered_attempt(db, attempt, hook_id=hook_id, event_id=alert["event_id"],
                                    delivered_run_id=delivered_run_id):
        return False
    if (action_run_config(task) or {}).get("workflow_key") != run.workflow_key:
        return False
    if schedule_declared_capability(task).capability_class != "read_only":
        return False
    owner = await db.get(User, task.owner_id)
    return (owner is not None and owner.is_active and await run_access(db, run, owner) == "write"
            and await has_viewer_binding(db, actor.id, run.project_id))
