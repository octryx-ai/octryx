"""A sign-in returns to the page the user asked for, on every path through the login page, and never off-site."""

from __future__ import annotations

import html
import re
from urllib.parse import parse_qs, urlsplit

import pytest
from sqlalchemy import select

from app.models import IdentityProvider, OAuthSession
from app.services.auth.return_target import safe_return_path
from app.services.oidc import _normalize_target_path

DEEP_LINK = "/chat?session_id=abc&area=help&tab=setup"
UNSAFE = ["", "chat", "https://evil.test/", "//evil.test", "/\\evil.test", "/\t/evil.test", "/\n/evil.test"]


async def _provider(db) -> IdentityProvider:
    provider = IdentityProvider(
        name="Example SSO",
        provider_type="oidc",
        issuer_url="https://issuer.example.com",
        client_id="client-123",
        authorization_endpoint="https://issuer.example.com/auth",
        token_endpoint="https://issuer.example.com/token",
        userinfo_endpoint="https://issuer.example.com/userinfo",
        jwks_uri="https://issuer.example.com/jwks",
        scopes_json=["openid"],
        is_active=True,
    )
    db.add(provider)
    await db.commit()
    return provider


def _sso_link(page: str) -> str:
    tag = re.search(r"<a [^>]*data-sso-link[^>]*>", page).group(0)
    assert 'target="_blank"' in tag and 'rel="noopener"' in tag
    return html.unescape(re.search(r'href="([^"]*)"', tag).group(1))


def _resume_link(page: str) -> str:
    return html.unescape(re.search(r'data-testid="sso-resume" href="([^"]*)"', page).group(1))


@pytest.mark.parametrize("raw", UNSAFE)
def test_an_unsafe_target_is_refused_everywhere(raw):
    assert safe_return_path(raw) is None
    assert _normalize_target_path(raw) == "/chat"


@pytest.mark.parametrize("raw", ["/chat/login", "/chat/login?next=/chat", "/chat/logout/", "/admin/login#x"])
def test_a_sign_in_page_is_no_return_target(raw):
    assert safe_return_path(raw) is None


def test_a_safe_target_keeps_its_query_and_an_oversized_one_is_never_cut():
    assert safe_return_path(DEEP_LINK) == _normalize_target_path(DEEP_LINK) == DEEP_LINK
    assert _normalize_target_path("/chat?q=" + "x" * 500) == "/chat"


@pytest.mark.asyncio
async def test_a_deep_link_survives_the_login_page_and_the_sso_start(client, db):
    await _provider(db)

    refused = await client.get(DEEP_LINK, follow_redirects=False)
    assert refused.status_code == 303
    location = urlsplit(refused.headers["location"])
    assert location.path == "/chat/login"
    assert parse_qs(location.query)["next"] == [DEEP_LINK]

    page = await client.get(refused.headers["location"])
    assert page.status_code == 200
    assert _resume_link(page.text) == DEEP_LINK
    assert 'data-testid="sso-retry-hint"' in page.text

    started = await client.get(_sso_link(page.text), follow_redirects=False)
    assert started.status_code == 307
    session = (await db.execute(select(OAuthSession))).scalar_one()
    assert session.redirect_path == DEEP_LINK


@pytest.mark.asyncio
async def test_an_unsafe_next_never_reaches_the_links(client, db):
    await _provider(db)

    page = await client.get("/chat/login", params={"next": "//evil.test"})

    assert "evil.test" not in page.text
    assert _resume_link(page.text) == "/chat"
    assert parse_qs(urlsplit(_sso_link(page.text)).query)["target"] == ["/chat"]


@pytest.mark.asyncio
async def test_a_failed_password_keeps_the_target_and_the_sso_option(client, db):
    await _provider(db)

    page = await client.post("/chat/login", data={"username": "admin", "password": "wrong", "next": DEEP_LINK})

    assert page.status_code == 401
    assert f'name="next" value="{html.escape(DEEP_LINK)}"' in page.text
    assert parse_qs(urlsplit(_sso_link(page.text)).query)["target"] == [DEEP_LINK]
