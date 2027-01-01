"""How a webhook call ended, and the hourly limit on what a webhook's calls start: Actions and flows share it."""

from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models.integration.webhook import Webhook, WebhookEvent

OUTCOME_STARTED = "started"
OUTCOME_GROUPED = "grouped"
OUTCOME_SKIPPED_RESOLVED = "skipped_resolved"
OUTCOME_SKIPPED_FILTERED = "skipped_filtered"
OUTCOME_SKIPPED_RATE_LIMIT = "skipped_rate_limit"
OUTCOME_NEEDS_SETUP = "needs_setup"
OUTCOME_COMPLETED = "completed"
OUTCOME_FAILED = "failed"
COUNTED_OUTCOMES = (OUTCOME_STARTED, OUTCOME_COMPLETED, OUTCOME_FAILED)

DEFAULT_RATE_LIMIT_PER_HOUR = 20


async def rate_limited(db: AsyncSession, webhook: Webhook, *, now: datetime) -> bool:
    # There is no "unlimited": a missing or non-positive limit is the safe default.
    limit = int(webhook.rate_limit_per_hour or 0)
    if limit <= 0:
        limit = DEFAULT_RATE_LIMIT_PER_HOUR
    started = (
        await db.execute(
            select(func.count())
            .select_from(WebhookEvent)
            .where(
                WebhookEvent.webhook_id == webhook.id,
                # A call counts once it started something: an Action, or a flow through its trigger event.
                or_(WebhookEvent.outcome.in_(COUNTED_OUTCOMES),
                    and_(WebhookEvent.outcome != OUTCOME_GROUPED, WebhookEvent.task_run_id.is_not(None))),
                WebhookEvent.is_test.is_(False),
                WebhookEvent.received_at >= now - timedelta(hours=1),
            )
        )
    ).scalar_one()
    return int(started) >= limit


__all__ = [
    "COUNTED_OUTCOMES",
    "DEFAULT_RATE_LIMIT_PER_HOUR",
    "OUTCOME_COMPLETED",
    "OUTCOME_FAILED",
    "OUTCOME_GROUPED",
    "OUTCOME_NEEDS_SETUP",
    "OUTCOME_SKIPPED_FILTERED",
    "OUTCOME_SKIPPED_RATE_LIMIT",
    "OUTCOME_SKIPPED_RESOLVED",
    "OUTCOME_STARTED",
    "rate_limited",
]
