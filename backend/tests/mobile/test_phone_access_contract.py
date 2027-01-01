"""A phone's token is checked against the phone itself on every request, on the one path every principal uses."""

from __future__ import annotations

from datetime import timedelta

import pytest
from sqlalchemy import select

from app.models import MobileDevice, RefreshToken, User
from app.models.security.oauth_provider import OAuthGrant
from app.services.auth.tokens import PHONE_SESSION_CLAIM, create_access_token
from app.services.mobile.session import mint_mobile_access_token
from app.services.phone_access.contract import ACCESS_CLAIM
from app.services.phone_access.phones import phone_refusal, revoke_user_phones
from app.services.phone_access.session import mobile_access_refusal, mobile_session_id
from app.time_utils import utc_now
from tests.devices.device_support import user_named
from tests.mobile.mobile_pairing_support import _paired_phone

ALLOWED = {"method": "GET", "path": "/api/v1/devices"}


async def _phone(client, db, username: str) -> tuple[User, MobileDevice]:
    user, _mac, _claimed = await _paired_phone(client, db, username)
    phone = (await db.execute(select(MobileDevice).where(MobileDevice.owner_user_id == user.id))).scalar_one()
    return user, phone


def test_the_token_claim_is_one_contract():
    assert PHONE_SESSION_CLAIM == ACCESS_CLAIM == "msid"


@pytest.mark.asyncio
async def test_a_phone_token_reaches_only_its_surfaces_and_only_for_its_owner(client, db):
    user, phone = await _phone(client, db, "phone-surface-owner")
    other = await user_named(db, "phone-surface-other")
    token = mint_mobile_access_token(user_id=user.id, device_id=phone.id)
    assert mobile_session_id(token) == phone.id

    assert await mobile_access_refusal(db, token, user_id=user.id, **ALLOWED) == ""
    refused = await mobile_access_refusal(db, token, user_id=user.id, method="DELETE", path=ALLOWED["path"])
    assert refused == "mobile_surface_not_allowed"
    assert await mobile_access_refusal(db, token, user_id=other.id, **ALLOWED) == "mobile_not_paired"
    unknown = mint_mobile_access_token(user_id=user.id, device_id="unknown-phone")
    assert await mobile_access_refusal(db, unknown, user_id=user.id, **ALLOWED) == "mobile_not_paired"


@pytest.mark.asyncio
async def test_a_web_login_token_is_no_phone_and_passes_untouched(db):
    user = await user_named(db, "plain-web-login")
    token = create_access_token(user.id)
    assert mobile_session_id(token) == ""
    assert await mobile_access_refusal(db, token, user_id=user.id, method="DELETE", path="/api/v1/anything") == ""


@pytest.mark.asyncio
async def test_every_condition_of_a_phone_login_ends_it(client, db):
    user, phone = await _phone(client, db, "phone-conditions")
    other = await user_named(db, "phone-conditions-other")
    grant = await db.get(OAuthGrant, phone.grant_id)
    login = await db.get(RefreshToken, grant.platform_refresh_token_id)
    assert await phone_refusal(db, None) == "mobile_not_paired"
    assert await phone_refusal(db, phone) == ""

    for row, name, value, reason in (
        (user, "is_active", False, "mobile_device_revoked"),
        (phone, "grant_id", None, "mobile_device_revoked"),
        (grant, "revoked_at", utc_now(), "mobile_device_revoked"),
        (grant, "user_id", other.id, "mobile_device_revoked"),
        (login, "revoked_at", utc_now(), "mobile_login_expired"),
        (login, "expires_at", utc_now() - timedelta(minutes=1), "mobile_login_expired"),
        (phone, "created_at", utc_now() - timedelta(days=91), "mobile_login_expired"),
    ):
        before = getattr(row, name)
        setattr(row, name, value)
        assert await phone_refusal(db, phone) == reason, name
        setattr(row, name, before)
        assert await phone_refusal(db, phone) == "", name
    assert await phone_refusal(db, phone, validity=timedelta(microseconds=1))== "mobile_login_expired"


@pytest.mark.asyncio
async def test_a_credential_change_ends_only_that_persons_phones(client, db):
    user, phone = await _phone(client, db, "phone-credential-change")
    _other, kept = await _phone(client, db, "phone-credential-kept")
    await revoke_user_phones(db, user_id=user.id, reason="credential change")
    await db.refresh(phone)
    await db.refresh(kept)
    assert (phone.status, phone.revoke_reason, phone.revoked_by) == ("revoked", "credential change", user.id)
    assert await phone_refusal(db, phone) == "mobile_device_revoked"
    assert await phone_refusal(db, kept) == ""
