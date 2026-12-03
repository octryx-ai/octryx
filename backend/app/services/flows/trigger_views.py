"""What a flow shows about its When: the change it last started on, or why it did not start (refused, skipped or
waiting for its quiet window)."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models.runtime.trigger import TriggerDelivery, TriggerEvent


async def last_trigger(db: AsyncSession, task: Any, viewer_id: str | None) -> dict[str, Any] | None:
    row = (await db.execute(select(TriggerDelivery, TriggerEvent).join(
        TriggerEvent, TriggerEvent.id == TriggerDelivery.event_id).where(TriggerDelivery.task_id == task.id).order_by(
        TriggerDelivery.created_at.desc()).limit(1))).first()
    if row is None:
        return None
    delivery, event = row
    # An item read with one person's access names itself to that person only; the others see that a change came.
    seen = event.audience in (None, viewer_id)
    title = (str(dict(event.data or {}).get("title") or "")[:200] or None) if seen else None
    return {"state": delivery.state, "reason": delivery.reason, "type": event.type, "source": event.source,
            "title": title, "task_run_id": delivery.task_run_id,
            "at": delivery.created_at.isoformat() if delivery.created_at else None}


__all__ = ["last_trigger"]
