"""A webhook's calls and the flows they start: the webhook admits a call for its bound flow (filter, grouping, hourly
limit), every flow start from a call counts against that limit, and the webhook's event says how it went."""

from __future__ import annotations

import logging
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ...models import Task, TriggerDelivery, TriggerEvent
from ...models.integration.webhook import Webhook, WebhookEvent
from ...time_utils import utc_now

logger = logging.getLogger(__name__)
HANDED = "Handed to the flow: it starts from this call's trigger event"
UNSIGNED = "A flow starts only on a real, signed call to its webhook: nothing started"
UNREADABLE = "The signed call carries nothing a flow can start on: nothing started"
WAITING_WORDS = "Waiting for the flow's quiet window"
LIMITED = "its webhook reached the starts per hour it allows"


def hand_to_flow(event: WebhookEvent, *, emitted: bool, signed: bool) -> None:
    # Written with the call's own decision, before the dispatcher can see the trigger event.
    event.parsed_message = HANDED if emitted else UNREADABLE if signed else UNSIGNED
    if not emitted:
        event.outcome, event.status, event.processed_at = "skipped", "skipped", utc_now()


def handed_result(webhook: Webhook, event: WebhookEvent, result: dict[str, Any]) -> dict[str, Any]:
    return {**result, "outcome": event.outcome, "message": event.parsed_message, "workspace_id": webhook.project_id,
            "action_id": webhook.task_id}


async def _call(db: AsyncSession, event: TriggerEvent) -> tuple[Webhook, WebhookEvent] | None:
    if not str(event.dedupe_key or "").startswith("webhook:"):
        return None
    webhook = await db.get(Webhook, event.source) if event.source else None
    if webhook is None or webhook.project_id != event.project_id:
        return None
    row_id = str(dict(event.data or {}).get("webhook_event_id") or "")
    row = await db.get(WebhookEvent, row_id) if row_id else None
    return (webhook, row) if row is not None and row.webhook_id == webhook.id else None


async def webhook_flow(db: AsyncSession, event: TriggerEvent) -> str | None:
    from ..inbound_alerts.admission import OUTCOME_STARTED

    call = await _call(db, event)
    return call[0].task_id if call is not None and call[0].task_id and call[1].outcome == OUTCOME_STARTED else None


def _counted(row: WebhookEvent) -> bool:
    from ..inbound_alerts.admission import COUNTED_OUTCOMES, OUTCOME_GROUPED

    return row.outcome in COUNTED_OUTCOMES or (row.outcome != OUTCOME_GROUPED and bool(row.task_run_id))


async def webhook_refusal(db: AsyncSession, event: TriggerEvent) -> str | None:
    # Only the webhook's severity filter may be passed by: a call it grouped or limited starts no flow, and a call
    # not counted yet starts one only under the webhook's hourly limit.
    from ..inbound_alerts.admission import OUTCOME_GROUPED, OUTCOME_SKIPPED_RATE_LIMIT, rate_limited

    call = await _call(db, event)
    if call is None or _counted(call[1]):
        return None
    webhook, row = call
    if row.outcome in (OUTCOME_GROUPED, OUTCOME_SKIPPED_RATE_LIMIT):
        return f"its webhook did not admit the call ({row.outcome})"
    return LIMITED if await rate_limited(db, webhook, now=utc_now()) else None


async def _announce(db: AsyncSession, webhook: Webhook, row: WebhookEvent, event: TriggerEvent, run_id: str) -> None:
    from ..outbound_webhook import emit_outbound_webhook_event

    try:
        async with db.begin_nested():
            await emit_outbound_webhook_event(db, event_type="alert.triggered", project_id=webhook.project_id,
                                              payload={"webhook_id": webhook.id, "event_id": row.id,
                                                       "task_run_id": run_id, "source_type": webhook.source_type,
                                                       "alert": dict(event.data or {})})
    except Exception:  # the outbound announcement never undoes the start
        logger.warning("trigger.webhook_announce_failed event_id=%s", row.id, exc_info=True)


async def note_webhook_delivery(db: AsyncSession, event: TriggerEvent, task: Task, delivery: TriggerDelivery) -> None:
    from ..inbound_alerts.admission import OUTCOME_FAILED, OUTCOME_STARTED
    from .trigger_delivery import STARTED, WAITING

    call = await _call(db, event)
    if call is None:
        return
    webhook, row = call
    if delivery.state == STARTED:
        if not _counted(row):
            row.task_run_id = delivery.task_run_id
        await _announce(db, webhook, row, event, delivery.task_run_id or "")
    if task.id != webhook.task_id:
        return
    if delivery.state == WAITING:
        row.parsed_message = WAITING_WORDS
        return
    row.processed_at = utc_now()
    if delivery.state == STARTED:
        row.status, row.task_run_id, row.parsed_message = "processed", delivery.task_run_id, "The flow started"
        return
    if row.outcome == OUTCOME_STARTED:
        row.outcome, row.status, row.error = OUTCOME_FAILED, "failed", str(delivery.reason or "")[:500]
    row.parsed_message = f"The flow did not start: {delivery.reason}"


__all__ = ["hand_to_flow", "handed_result", "note_webhook_delivery", "webhook_flow", "webhook_refusal"]
