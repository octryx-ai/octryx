"""Whether the web login an OAuth grant was issued from is still alive."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import RefreshToken
from ...models.security.oauth_provider import OAuthGrant
from ...time_utils import ensure_utc, utc_now_aware

_LOGIN_CHAIN_MAX_HOPS = 500


async def grant_login_alive(db: AsyncSession, grant: OAuthGrant) -> bool:
    if not grant.platform_refresh_token_id:
        return False
    current = await db.get(RefreshToken, grant.platform_refresh_token_id)
    hops = 0
    while current is not None and hops < _LOGIN_CHAIN_MAX_HOPS:
        successor = (
            await db.execute(select(RefreshToken).where(RefreshToken.rotated_from_id == current.id))
        ).scalar_one_or_none()
        if successor is None:
            break
        current = successor
        hops += 1
    if current is None:
        return False
    if current.revoked_at is not None:
        return False
    return ensure_utc(current.expires_at) > utc_now_aware()


__all__ = ["grant_login_alive"]
