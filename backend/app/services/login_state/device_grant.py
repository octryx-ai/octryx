"""Whether a registered device's background grant is still good."""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from ...models import UserDevice
from ...models.security.device import DEVICE_STATUS_ACTIVE
from ...models.security.oauth_provider import OAuthGrant
from ...time_utils import ensure_utc, utc_now_aware
from .device_validity import login_expires_at, login_validity

DEVICE_GRANT_ABSOLUTE_LIFETIME = timedelta(days=90)

REASON_DEVICE_GRANT_REVOKED = "device_grant_revoked"
REASON_DEVICE_GRANT_EXPIRED = "device_grant_expired"
# The platform's device login validity (``device_validity``) ended: ``device enable`` again.
REASON_DEVICE_LOGIN_EXPIRED = "device_login_expired"
REASON_DEVICE_REVOKED = "device_revoked"


async def device_grant_refusal(db: AsyncSession, grant: OAuthGrant) -> str:
    if grant.revoked_at is not None:
        return REASON_DEVICE_GRANT_REVOKED
    if ensure_utc(grant.created_at) + DEVICE_GRANT_ABSOLUTE_LIFETIME <= utc_now_aware():
        return REASON_DEVICE_GRANT_EXPIRED
    device = await db.get(UserDevice, grant.device_id)
    if device is None or device.status != DEVICE_STATUS_ACTIVE or device.owner_user_id != grant.user_id:
        return REASON_DEVICE_REVOKED
    if device_login_expired(device, await login_validity(db)):
        return REASON_DEVICE_LOGIN_EXPIRED
    return ""


def device_login_expired(device: UserDevice, validity: timedelta) -> bool:
    return login_expires_at(device.created_at, validity) <= utc_now_aware()


__all__ = [
    "DEVICE_GRANT_ABSOLUTE_LIFETIME",
    "REASON_DEVICE_GRANT_EXPIRED",
    "REASON_DEVICE_GRANT_REVOKED",
    "REASON_DEVICE_LOGIN_EXPIRED",
    "REASON_DEVICE_REVOKED",
    "device_grant_refusal",
    "device_login_expired",
]
