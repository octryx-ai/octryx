"""An authorization error redirected to a validated client carries its ``state`` (RFC 6749 section 4.1.2.1)."""

from __future__ import annotations

from urllib.parse import parse_qs, urlsplit

import pytest
import pytest_asyncio

from app.models.security.oauth_provider import OAuthClient
from app.services.security_scope_contract import allowed_api_key_scopes

REDIRECT = "https://client.example/callback"
STATE = "abc &=+/%"
SAME_ORIGIN = {"origin": "http://test", "referer": "http://test/oauth/authorize"}

REFUSALS = [
    ({"response_type": "token"}, "unsupported_response_type"),
    ({"code_challenge": ""}, "invalid_request"),
    ({"code_challenge_method": "plain"}, "invalid_request"),
    ({"scope": ""}, "invalid_scope"),
    ({"scope": "no:such-scope"}, "invalid_scope"),
    ({"resource": "https://elsewhere.example/mcp"}, "invalid_target"),
]


@pytest_asyncio.fixture
async def query(db) -> dict[str, str]:
    db.add(OAuthClient(client_id="oec_state", client_name="State", redirect_uris=[REDIRECT],
                       grant_types=["authorization_code"], scopes=[], token_endpoint_auth_method="none",
                       registration_source="dynamic"))
    await db.flush()
    return {"client_id": "oec_state", "redirect_uri": REDIRECT, "response_type": "code",
            "scope": sorted(allowed_api_key_scopes())[0], "code_challenge": "challenge",
            "code_challenge_method": "S256", "state": STATE}


def _redirected(response) -> dict[str, list[str]]:
    assert response.status_code == 302, response.text
    target = urlsplit(response.headers["location"])
    assert f"{target.scheme}://{target.netloc}{target.path}" == REDIRECT
    return parse_qs(target.query, keep_blank_values=True)


@pytest.mark.parametrize(("change", "error"), REFUSALS)
async def test_an_error_redirect_returns_the_state(client, query, change, error):
    answer = _redirected(await client.get("/oauth/authorize", params=query | change, follow_redirects=False))
    assert (answer["error"], answer.get("state")) == ([error], [STATE])


@pytest.mark.parametrize(("change", "error"), REFUSALS)
async def test_an_error_redirect_invents_no_state(client, query, change, error):
    del query["state"]
    answer = _redirected(await client.get("/oauth/authorize", params=query | change, follow_redirects=False))
    assert answer["error"] == [error]
    assert "state" not in answer


@pytest.mark.parametrize(("change", "error"), [
    ({"scope": "no:such-scope"}, "invalid_scope"),
    ({"decision": "deny"}, "access_denied"),
])
async def test_the_consent_decision_returns_the_state(admin_client, query, change, error):
    form = {"decision": "approve", **query, **change}
    response = await admin_client.post(
        "/oauth/authorize/decision", data=form, headers=SAME_ORIGIN, follow_redirects=False)
    answer = _redirected(response)
    assert (answer["error"], answer.get("state")) == ([error], [STATE])


@pytest.mark.parametrize("change", [
    {"redirect_uri": "https://attacker.example/callback"},
    {"redirect_uri": ""},
    {"client_id": "oec_unknown"},
])
async def test_an_unvalidated_redirect_gets_neither_a_redirect_nor_the_state(client, query, change):
    query["state"] = "state-of-an-unvalidated-request"
    response = await client.get("/oauth/authorize", params=query | {"scope": ""} | change, follow_redirects=False)
    assert response.status_code == 400
    assert "location" not in response.headers
    assert query["state"] not in response.text
