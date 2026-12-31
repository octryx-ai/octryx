"""Notify a person when an administrator changes how their account is recovered."""

from __future__ import annotations

import logging

from sqlalchemy.ext.asyncio import AsyncSession

from .notification_outbox import create_notification

logger = logging.getLogger(__name__)


async def notify_email_changed(db: AsyncSession, user_id: str) -> None:
    await _notify(db, user_id, "Your email address was changed by an administrator")


async def notify_password_reset(db: AsyncSession, user_id: str) -> None:
    await _notify(db, user_id, "Your password was reset by an administrator")


async def _notify(db: AsyncSession, user_id: str, title: str) -> None:
    try:
        await create_notification(db, user_id=user_id, notification_type="account_recovery", title=title,
                                  body="If you did not ask for this, contact your security team.")
    except Exception:  # noqa: BLE001 - the notice never blocks the recovery itself
        logger.warning("account recovery notice failed", exc_info=True)


__all__ = ["notify_email_changed", "notify_password_reset"]
