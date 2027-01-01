"""The check of a phone's access token on every request: its surface, its owner and the phone itself."""

from __future__ import annotations

import jwt
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import MobileDevice
from .contract import ACCESS_CLAIM, REASON_SURFACE
from .phones import phone_refusal
from .surfaces import phone_may_use


def mobile_session_id(token: str) -> str:
    # Reads the claim only; it says nothing about the signature, which authentication verifies.
    try:
        claims = jwt.decode(token, options={"verify_signature": False})
    except jwt.PyJWTError:
        return ""
    value = claims.get(ACCESS_CLAIM) if isinstance(claims, dict) else None
    return value if isinstance(value, str) else ""


async def mobile_access_refusal(db: AsyncSession, token: str, *, user_id: str, method: str, path: str) -> str:
    device_id = mobile_session_id(token)
    if not device_id:
        return ""
    if not phone_may_use(method, path):
        return REASON_SURFACE
    device = await db.get(MobileDevice, device_id)
    if device is not None and device.owner_user_id != user_id:
        device = None
    return await phone_refusal(db, device)


__all__ = ["mobile_access_refusal", "mobile_session_id"]
