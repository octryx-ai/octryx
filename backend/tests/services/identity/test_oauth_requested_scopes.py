"""The scopes an authorization request names: known ones in order, never an unknown or an empty set."""

from __future__ import annotations

from urllib.parse import parse_qs, urlsplit

import pytest

from app.models.security.oauth_provider import OAuthClient
from app.services.oauth_provider import clients
from app.services.security_scope_contract import allowed_api_key_scopes

REDIRECT = "https://client.example/callback"


def test_known_scopes_keep_the_requested_order():
    first, second = sorted(allowed_api_key_scopes())[:2]
    assert clients.requested_authorization_scopes(f" {second}  {first} ") == [second, first]


@pytest.mark.parametrize(("raw", "message"), [
    ("", "At least one scope is required"),
    (None, "At least one scope is required"),
    ("   ", "At least one scope is required"),
    ("no:such-scope", "Unknown scopes requested: ['no:such-scope']"),
])
def test_an_unknown_or_empty_scope_is_refused(raw, message):
    with pytest.raises(clients.OAuthClientRegistrationError) as error:
        clients.requested_authorization_scopes(raw)
    assert str(error.value) == message


@pytest.mark.parametrize(("scope", "description"), [
    ("", "At least one scope is required"),
    ("no:such-scope", "Unknown scopes requested: ['no:such-scope']"),
])
async def test_the_authorize_page_redirects_with_invalid_scope(client, db, scope, description):
    db.add(OAuthClient(client_id="oec_scopes", client_name="Scopes", redirect_uris=[REDIRECT],
                       grant_types=["authorization_code"], scopes=[], token_endpoint_auth_method="none",
                       registration_source="dynamic"))
    await db.flush()
    response = await client.get("/oauth/authorize", follow_redirects=False, params={
        "client_id": "oec_scopes", "redirect_uri": REDIRECT, "response_type": "code", "scope": scope,
        "code_challenge": "challenge", "code_challenge_method": "S256"})
    assert response.status_code == 302
    target = urlsplit(response.headers["location"])
    assert f"{target.scheme}://{target.netloc}{target.path}" == REDIRECT
    assert parse_qs(target.query) == {"error": ["invalid_scope"], "error_description": [description]}
