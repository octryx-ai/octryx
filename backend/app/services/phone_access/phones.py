"""Whether a paired phone's login still holds, and ending every phone of a person."""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import MobileDevice, User
from ...models.security.mobile import MOBILE_ACTIVE, MOBILE_REVOKED
from ...models.security.oauth_provider import OAuthGrant
from ...time_utils import utc_now, utc_now_aware
from ..login_state.device_validity import login_expires_at, login_validity
from ..login_state.web_login import grant_login_alive
from .contract import REASON_LOGIN_EXPIRED, REASON_NOT_PAIRED, REASON_REVOKED


async def phone_refusal(db: AsyncSession, device: MobileDevice | None, *, validity: timedelta | None = None) -> str:
    if device is None:
        return REASON_NOT_PAIRED
    if device.status != MOBILE_ACTIVE:
        return REASON_REVOKED
    owner = await db.get(User, device.owner_user_id)
    if owner is None or not owner.is_active:
        return REASON_REVOKED
    # The octryx-claude login the phone was paired from: revoking it (logout, admin, credential change) ends the phone.
    grant = await db.get(OAuthGrant, device.grant_id) if device.grant_id else None
    if grant is None or grant.revoked_at is not None or grant.user_id != device.owner_user_id:
        return REASON_REVOKED
    # ... and the web login that login is tied to: signing out of the platform (or its expiry) ends the phone too.
    if not await grant_login_alive(db, grant):
        return REASON_LOGIN_EXPIRED
    if login_expires_at(device.created_at, validity or await login_validity(db)) <= utc_now_aware():
        return REASON_LOGIN_EXPIRED
    return ""


async def revoke_user_phones(db: AsyncSession, *, user_id: str, reason: str) -> None:
    await db.execute(
        update(MobileDevice)
        .where(MobileDevice.owner_user_id == user_id, MobileDevice.status == MOBILE_ACTIVE)
        .values(status=MOBILE_REVOKED, revoked_at=utc_now(), revoked_by=user_id, revoke_reason=reason[:200])
    )
    await db.flush()


__all__ = ["phone_refusal", "revoke_user_phones"]
