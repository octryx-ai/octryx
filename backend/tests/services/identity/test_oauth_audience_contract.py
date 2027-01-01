"""The token audiences the authorization server knows, and the device audience's binding to a device grant."""

from __future__ import annotations

from datetime import timedelta

import pytest

from app.models.security.oauth_provider import OAuthClient, OAuthGrant
from app.services.oauth_provider import OAuthFlowError, refresh_with_token, verify_access_token
from app.services.oauth_provider.audiences import (
    DEVICE_ACCESS_TOKEN_MINUTES,
    DEVICE_AUDIENCE,
    GATEWAY_AUDIENCE,
    KNOWLEDGE_MCP_MOUNT_PATH,
    KNOWLEDGE_MCP_STREAMABLE_PATH,
)
from app.services.oauth_provider.resource_indicators import resolve_resource_indicator
from app.services.oauth_provider.tokens import DEFAULT_RESOURCE_AUDIENCE
from app.time_utils import utc_now
from tests.devices.device_support import device_with_grant, oauth_client, user_named

ISSUER = "https://octryx.example.invalid"


def test_the_wire_values_are_fixed():
    # Launchers, devices and MCP clients in the field send these exact values.
    assert DEVICE_AUDIENCE == "octryx-device"
    assert GATEWAY_AUDIENCE == "octryx-model-gateway"
    assert (KNOWLEDGE_MCP_MOUNT_PATH, KNOWLEDGE_MCP_STREAMABLE_PATH) == ("/api/v1/mcp/knowledge-protocol", "/mcp")
    assert DEVICE_ACCESS_TOKEN_MINUTES == 15


def test_only_known_resources_resolve():
    mcp_url = f"{ISSUER}{KNOWLEDGE_MCP_MOUNT_PATH}{KNOWLEDGE_MCP_STREAMABLE_PATH}"
    for audience in (DEFAULT_RESOURCE_AUDIENCE, GATEWAY_AUDIENCE, DEVICE_AUDIENCE):
        assert resolve_resource_indicator(audience, issuer=ISSUER) == audience
    assert resolve_resource_indicator(mcp_url, issuer=f"{ISSUER}/") == DEFAULT_RESOURCE_AUDIENCE
    assert resolve_resource_indicator(None, issuer=ISSUER) is None
    with pytest.raises(OAuthFlowError) as refused:
        resolve_resource_indicator(f"{mcp_url}/other", issuer=ISSUER)
    assert refused.value.error == "invalid_target"


async def _client(db) -> OAuthClient:
    return await oauth_client(db)


@pytest.mark.asyncio
async def test_a_device_grant_refreshes_to_a_short_device_token(db):
    user = await user_named(db, "audience-device")
    _device, refresh = await device_with_grant(db, user)
    issued = await refresh_with_token(db, client=await _client(db), refresh_token=refresh, resource=DEVICE_AUDIENCE)
    assert issued["expires_in"] == DEVICE_ACCESS_TOKEN_MINUTES * 60
    claims = verify_access_token(issued["access_token"], audience=DEVICE_AUDIENCE)
    assert claims is not None and claims["sub"] == user.id


@pytest.mark.asyncio
async def test_a_revoked_or_expired_device_cannot_refresh(db):
    for username, changes in (
        ("audience-revoked", {"status": "revoked"}),
        ("audience-expired", {"created_at": utc_now() - timedelta(days=91)}),
    ):
        device, refresh = await device_with_grant(db, await user_named(db, username))
        for name, value in changes.items():
            setattr(device, name, value)
        await db.flush()
        with pytest.raises(OAuthFlowError) as refused:
            await refresh_with_token(db, client=await _client(db), refresh_token=refresh, resource=DEVICE_AUDIENCE)
        assert refused.value.error == "invalid_grant"


@pytest.mark.asyncio
async def test_a_grant_without_a_device_never_gets_a_device_token(db):
    import uuid

    from app.models import RefreshToken
    from app.models.security.oauth_provider import OAuthRefreshToken
    from app.services.oauth_provider.tokens import hash_token

    user, client = await user_named(db, "audience-no-device"), await _client(db)
    login = RefreshToken(user_id=user.id, token_hash=f"test-{uuid.uuid4().hex}", expires_at=utc_now() + timedelta(days=1))
    db.add(login)
    await db.flush()
    grant = OAuthGrant(user_id=user.id, client_id=client.client_id, scopes=["read"], platform_refresh_token_id=login.id)
    db.add(grant)
    await db.flush()
    db.add(OAuthRefreshToken(token_hash=hash_token("web-refresh"), grant_id=grant.id, client_id=client.client_id,
                             user_id=user.id, scopes=["read"], expires_at=utc_now() + timedelta(days=1)))
    await db.flush()
    with pytest.raises(OAuthFlowError) as refused:
        await refresh_with_token(db, client=client, refresh_token="web-refresh", resource=DEVICE_AUDIENCE)
    assert refused.value.error == "invalid_target"
