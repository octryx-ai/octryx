from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from ...models import NotificationPreference, NotificationSubscription


async def notification_preferences(db: AsyncSession, user_id: str) -> NotificationPreference:
    pref = await db.get(NotificationPreference, user_id)
    if pref is None:
        pref = NotificationPreference(user_id=user_id)
        db.add(pref)
        await db.flush()
    return pref


def delivery_allowed_by_preferences(subscription: NotificationSubscription, pref: NotificationPreference) -> bool:
    """The person's channel switches gate their catch-all (``*``) subscriptions."""
    if str(subscription.event_type or "*").strip() not in ("", "*"):
        return True
    if subscription.channel_type == "email":
        return bool(pref.email_enabled)
    if subscription.channel_type == "slack":
        return bool(pref.slack_enabled)
    if subscription.channel_type == "teams":
        return bool(pref.teams_enabled)
    return False
