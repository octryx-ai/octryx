"""Whether a login still counts: the web login chain, the device login validity and the device grant."""

from __future__ import annotations

import uuid
from datetime import timedelta

import pytest

from app.models import RefreshToken, SystemConfig, UserDevice
from app.models.security.oauth_provider import OAuthGrant
from app.services.login_state.device_grant import DEVICE_GRANT_ABSOLUTE_LIFETIME, device_grant_refusal
from app.services.login_state.device_validity import CONFIG_KEY, login_validity, set_login_validity
from app.services.login_state.web_login import grant_login_alive
from app.time_utils import utc_now
from tests.devices.device_support import device_with_grant, oauth_client, user_named


async def _web_login(db, user, *, rotated_from: str | None = None, days: int = 30) -> RefreshToken:
    row = RefreshToken(user_id=user.id, token_hash=f"test-{uuid.uuid4().hex}", rotated_from_id=rotated_from,
                       expires_at=utc_now() + timedelta(days=days))
    db.add(row)
    await db.flush()
    return row


async def _grant(db, user, login_id: str | None) -> OAuthGrant:
    client = await oauth_client(db)
    grant = OAuthGrant(user_id=user.id, client_id=client.client_id, scopes=["read"], platform_refresh_token_id=login_id)
    db.add(grant)
    await db.flush()
    return grant


@pytest.mark.asyncio
async def test_a_grant_follows_its_web_login_through_every_rotation(db):
    user = await user_named(db, "login-chain")
    first = await _web_login(db, user)
    grant = await _grant(db, user, first.id)
    assert await grant_login_alive(db, grant)

    first.revoked_at = utc_now()
    second = await _web_login(db, user, rotated_from=first.id)
    await db.flush()
    assert await grant_login_alive(db, grant)  # rotation revokes the old token, the login goes on

    second.revoked_at = utc_now()
    await db.flush()
    assert not await grant_login_alive(db, grant)  # signed out


@pytest.mark.asyncio
async def test_an_expired_or_unbound_login_is_not_alive(db):
    user = await user_named(db, "login-expired")
    expired = await _web_login(db, user, days=-1)
    assert not await grant_login_alive(db, await _grant(db, user, expired.id))
    assert not await grant_login_alive(db, await _grant(db, user, None))


@pytest.mark.asyncio
async def test_the_validity_is_stored_normalized_and_a_broken_value_falls_back_to_the_default(db):
    admin = await user_named(db, "validity-admin")
    assert await login_validity(db) == timedelta(days=90)
    assert await set_login_validity(db, value=" 12H ", actor_id=admin.id) == "12h"
    assert await login_validity(db) == timedelta(hours=12)
    with pytest.raises(ValueError, match="device_login_validity_invalid"):
        await set_login_validity(db, value="366d", actor_id=admin.id)

    row = (await db.execute(SystemConfig.__table__.select().where(SystemConfig.key == CONFIG_KEY))).one()
    assert row.value == "12h"
    await db.execute(SystemConfig.__table__.update().where(SystemConfig.key == CONFIG_KEY).values(value="forever"))
    db.expire_all()
    assert await login_validity(db) == timedelta(days=90)


@pytest.mark.asyncio
async def test_a_device_grant_is_refused_for_each_reason_on_its_own(db):
    user = await user_named(db, "grant-owner")
    other = await user_named(db, "grant-other")
    device, _refresh = await device_with_grant(db, user)
    grant = await db.get(OAuthGrant, device.grant_id)
    assert await device_grant_refusal(db, grant) == ""

    async def refusal_with(row, **changes) -> str:
        before = {name: getattr(row, name) for name in changes}
        for name, value in changes.items():
            setattr(row, name, value)
        try:
            return await device_grant_refusal(db, grant)
        finally:
            for name, value in before.items():
                setattr(row, name, value)

    past_lifetime = utc_now() - DEVICE_GRANT_ABSOLUTE_LIFETIME - timedelta(minutes=1)
    assert await refusal_with(grant, revoked_at=utc_now()) == "device_grant_revoked"
    assert await refusal_with(grant, created_at=past_lifetime) == "device_grant_expired"
    assert await refusal_with(device, status="revoked") == "device_revoked"
    assert await refusal_with(device, owner_user_id=other.id) == "device_revoked"
    assert await refusal_with(device, created_at=utc_now() - timedelta(days=91)) == "device_login_expired"
    assert await device_grant_refusal(db, grant) == ""


@pytest.mark.asyncio
async def test_a_grant_without_its_device_is_refused(db):
    user = await user_named(db, "grant-no-device")
    device, _refresh = await device_with_grant(db, user)
    grant = await db.get(OAuthGrant, device.grant_id)
    with db.no_autoflush:
        grant.device_id = "missing-device"
        assert await db.get(UserDevice, "missing-device") is None
        assert await device_grant_refusal(db, grant) == "device_revoked"
        grant.device_id = device.id
