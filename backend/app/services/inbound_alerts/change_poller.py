"""Tracker changes of the installed providers as an inbound source (automation V7; replaces the inert watcher rules)."""

from __future__ import annotations

import asyncio
import logging
import math
from collections.abc import Awaitable, Callable, Mapping
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ...models.integration.webhook import Webhook, WebhookEvent
from ...time_utils import utc_now
from ..inbound_alert_format import POLLED_SOURCE_TYPES, normalize_alert
from .call_guard import claim_delivery_key
from .intake_trigger import IntakeTaskTypes
from .trigger import receive_alert

logger = logging.getLogger(__name__)

POLL_INTERVAL_SECONDS = 300
POLL_MAX_ITEMS = 50
STATE_POLL_FAILED = "change_read_failed"

# (db, webhook, since, limit) -> changes oldest first, each with ``_updated_utc`` (naive-UTC ISO).
ChangeFetcher = Callable[[AsyncSession, Webhook, datetime, int], Awaitable[list[dict[str, Any]]]]


def poll_window_minutes(since: datetime) -> int:
    return max(1, math.ceil((utc_now() - since).total_seconds() / 60) + 1)


def utc_timestamp(value: Any) -> str | None:
    text = str(value or "").strip()
    if not text:
        return None
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00").replace(" ", "T", 1))
    except ValueError:
        try:
            parsed = datetime.strptime(text, "%Y-%m-%dT%H:%M:%S.%f%z")
        except ValueError:
            return None
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone(UTC).replace(tzinfo=None)
    return parsed.isoformat()


def change_fetchers() -> dict[str, ChangeFetcher]:
    from app.connector_registry import providers, resolve

    return {p.poll[0]: resolve(p.poll[2]) for p in providers().values() if p.poll}


def _next_cursor(changes: list[dict[str, Any]], *, since: datetime, current: datetime) -> datetime:
    if len(changes) < POLL_MAX_ITEMS:
        return current
    last = changes[-1].get("_updated_utc")
    try:
        cursor = datetime.fromisoformat(str(last)) if last else None
    except ValueError:
        cursor = None
    return cursor if cursor is not None and cursor > since else current


def _due(webhook: Webhook, now: datetime) -> bool:
    return webhook.last_polled_at is None or (now - webhook.last_polled_at).total_seconds() >= POLL_INTERVAL_SECONDS


async def poll_change_sources(
    db: AsyncSession,
    *,
    fetchers: Mapping[str, ChangeFetcher],
    intake_task_types: IntakeTaskTypes,
    now: datetime | None = None,
    scheduler: Any = None,
    force: bool = False,
) -> list[dict[str, Any]]:
    current = now or utc_now()
    webhooks = (
        await db.execute(
            select(Webhook).where(Webhook.is_active.is_(True), Webhook.source_type.in_(sorted(POLLED_SOURCE_TYPES)))
        )
    ).scalars().all()
    results: list[dict[str, Any]] = []
    for webhook in webhooks:
        if not force and not _due(webhook, current):
            continue
        since = webhook.last_polled_at or (current - timedelta(seconds=POLL_INTERVAL_SECONDS))
        webhook_id = webhook.id
        try:
            changes = await fetchers[webhook.source_type](db, webhook, since, POLL_MAX_ITEMS)
        except Exception as exc:
            logger.warning("inbound_alert.poll_failed webhook_id=%s", webhook_id, exc_info=True)
            reason = str(exc) if str(exc).isidentifier() else type(exc).__name__
            db.add(WebhookEvent(webhook_id=webhook_id, status="failed", outcome="failed", alert_title="Change check",
                                parsed_message="Could not read the changes; checked again in 5 minutes",
                                error=f"{STATE_POLL_FAILED}:{reason}"[:500], processed_at=current))
            webhook.last_polled_at = current
            await db.commit()
            continue
        for change in changes:
            alert_payload = {key: value for key, value in change.items() if not key.startswith("_")}
            fingerprint = normalize_alert(webhook.source_type, alert_payload).fingerprint
            # The window overlaps by a minute (and a full batch is re-read from its last item): an item already
            # handed over is not handed over again.
            if not await claim_delivery_key(db, webhook_id, f"poll:{fingerprint}"):
                continue
            results.append(await receive_alert(db, webhook=webhook, body=b"", payload=alert_payload, verified=True,
                                               scheduler=scheduler, intake_task_types=intake_task_types))
        webhook.last_polled_at = _next_cursor(changes, since=since, current=current)
        if len(changes) >= POLL_MAX_ITEMS and webhook.last_polled_at == current:
            db.add(WebhookEvent(webhook_id=webhook_id, status="skipped", outcome="failed", alert_title="Change check",
                                parsed_message=f"More than {POLL_MAX_ITEMS} changes share one update time; "
                                               "the rest could not be read",
                                error=f"{STATE_POLL_FAILED}:batch_not_advancing", processed_at=current))
        await db.commit()
    return results


class ChangeSourcePollWorker:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession], *, fetchers: Mapping[str, ChangeFetcher],
                 intake_task_types: IntakeTaskTypes, tick_seconds: int = 60) -> None:
        self._session_factory = session_factory
        self._fetchers = fetchers
        self._intake_task_types = intake_task_types
        self._tick = max(5, int(tick_seconds))
        self._task: asyncio.Task | None = None
        self._stop = asyncio.Event()

    async def start(self) -> None:
        if self._task is None or self._task.done():
            self._stop.clear()
            self._task = asyncio.create_task(self._loop())

    async def stop(self) -> None:
        self._stop.set()
        if self._task is not None:
            await self._task
        self._task = None

    async def run_once(self) -> list[dict[str, Any]]:
        async with self._session_factory() as db:
            return await poll_change_sources(db, fetchers=self._fetchers, intake_task_types=self._intake_task_types)

    async def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                await self.run_once()
            except Exception:
                logger.exception("Change source poll iteration failed")
            try:
                await asyncio.wait_for(self._stop.wait(), timeout=self._tick)
            except TimeoutError:
                continue


__all__ = [
    "POLL_INTERVAL_SECONDS",
    "ChangeSourcePollWorker",
    "change_fetchers",
    "poll_change_sources",
    "poll_window_minutes",
    "utc_timestamp",
]
