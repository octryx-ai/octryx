from __future__ import annotations

from datetime import timedelta

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.error_facts import error_text
from app.services.notification_delivery.access import channel_plugin_id
from app.services.notification_delivery.constants import DELIVERY_RETRY_DELAYS_SECONDS

from ...models import NotificationDeliveryLog
from ...plugins import plugin_manager
from ...time_utils import utc_now


def resolve_delivery_channel(row: NotificationDeliveryLog):
    plugin_id = channel_plugin_id(row.channel_type)
    if row.channel_config_id is not None:
        return plugin_manager.get_channel(str(row.channel_config_id))
    match = plugin_manager.get_single_channel_for_plugin(plugin_id)
    return match[1] if match else None


def schedule_retry(row: NotificationDeliveryLog, error: str) -> None:
    row.retry_count = int(row.retry_count or 0) + 1
    row.last_error = (error or "").strip()[:4000] or "delivery_failed"
    if row.retry_count > len(DELIVERY_RETRY_DELAYS_SECONDS):
        row.status = "dead_letter"
        row.next_retry_at = None
        return
    delay = DELIVERY_RETRY_DELAYS_SECONDS[row.retry_count - 1]
    row.status = "retrying"
    row.next_retry_at = utc_now() + timedelta(seconds=delay)


async def process_notification_delivery_batch(db: AsyncSession, *, batch_size: int = 20) -> int:
    now = utc_now()
    rows = (
        (
            await db.execute(
                select(NotificationDeliveryLog)
                .where(
                    NotificationDeliveryLog.status.in_(("pending", "retrying")),
                    or_(
                        NotificationDeliveryLog.next_retry_at.is_(None),
                        NotificationDeliveryLog.next_retry_at <= now,
                    ),
                )
                .order_by(NotificationDeliveryLog.created_at.asc())
                .limit(max(1, min(batch_size, 100)))
            )
        )
        .scalars()
        .all()
    )
    processed = 0
    for row in rows:
        channel = resolve_delivery_channel(row)
        if channel is None:
            schedule_retry(row, f"No active channel available for {row.channel_type}")
            processed += 1
            continue
        try:
            success = await channel.send_message(row.target, row.body, subject=row.subject)
        except Exception as exc:
            success = False
            row.last_error = error_text("notification_delivery_failed", exc)
        if success:
            row.status = "sent"
            row.sent_at = utc_now()
            row.next_retry_at = None
            row.last_error = None
        else:
            schedule_retry(row, row.last_error or "Delivery failed")
        processed += 1
    if processed:
        await db.commit()
    return processed
