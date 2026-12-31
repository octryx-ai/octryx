from __future__ import annotations

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from ...models import Notification
from .best_effort import queue_best_effort
from .preferences import notification_preferences
from .queueing import enqueue_outbound_notification_deliveries


async def create_notification(
    db: AsyncSession,
    *,
    user_id: str,
    notification_type: str,
    title: str,
    body: str | None = None,
    link: str | None = None,
    payload: dict | None = None,
    project_id: str | None = None,
) -> Notification | None:
    pref = await notification_preferences(db, user_id)
    notification: Notification | None = None
    if pref.in_app_enabled:
        notification = Notification(
            id=str(uuid.uuid4()),
            user_id=user_id,
            type=notification_type,
            title=title,
            body=body,
            link=link,
        )
        db.add(notification)
        await db.flush()
    await queue_best_effort(
        db,
        enqueue_outbound_notification_deliveries,
        notification_id=notification.id if notification else None,
        user_id=user_id,
        notification_type=notification_type,
        title=title,
        body=body,
        link=link,
        payload=payload,
        project_id=project_id,
    )
    return notification
