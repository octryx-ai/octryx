"""The phone's web session: issuing its short access tokens and reading the phone from a request."""

# ``phone_access`` checks the phone on every request, below authentication.

from __future__ import annotations

import jwt
from fastapi import HTTPException, Request

from app.services.auth.tokens import JWT_ALGORITHM, JWT_AUDIENCE, JWT_ISSUER, decode_token

from ...auth_cookie_policy import PHONE_ACCESS_COOKIE
from ...config import get_settings
from ...time_utils import utc_now_aware
from ..phone_access.session import mobile_access_refusal, mobile_session_id
from ..phone_access.surfaces import PHONE_SURFACES, phone_may_use
from .contract import ACCESS_CLAIM, ACCESS_TOKEN_TTL


def mint_mobile_access_token(*, user_id: str, device_id: str) -> str:
    settings = get_settings()
    payload = {"sub": user_id, "exp": utc_now_aware() + ACCESS_TOKEN_TTL, "aud": JWT_AUDIENCE, "iss": JWT_ISSUER,
               ACCESS_CLAIM: device_id}
    return jwt.encode(payload, settings.jwt_secret, algorithm=JWT_ALGORITHM)


def verified_phone_id(token: str, *, user_id: str) -> str:
    try:
        if decode_token(token, allow_phone=True) != user_id:
            return ""
    except HTTPException:  # any invalid token is no phone
        return ""
    return mobile_session_id(token)


def request_phone_id(request: Request, *, user_id: str) -> str:
    return verified_phone_id(str(request.cookies.get(PHONE_ACCESS_COOKIE) or ""), user_id=user_id)


__all__ = ["PHONE_SURFACES", "mint_mobile_access_token", "mobile_access_refusal", "mobile_session_id", "phone_may_use",
           "request_phone_id", "verified_phone_id"]
