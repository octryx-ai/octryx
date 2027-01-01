"""The token claim that names a phone, and why a phone is refused."""

from __future__ import annotations

ACCESS_CLAIM = "msid"

REASON_NOT_PAIRED = "mobile_not_paired"
REASON_REVOKED = "mobile_device_revoked"
REASON_LOGIN_EXPIRED = "mobile_login_expired"
REASON_SURFACE = "mobile_surface_not_allowed"

__all__ = ["ACCESS_CLAIM", "REASON_LOGIN_EXPIRED", "REASON_NOT_PAIRED", "REASON_REVOKED", "REASON_SURFACE"]
