"""Credentials in a URL's authority are found however they are written, and a token URL with them is refused."""

from __future__ import annotations

import pytest

from app.services.connector_auth.oidc_client_credentials import token_url_problem
from app.services.url_userinfo import carries_userinfo


@pytest.mark.parametrize(
    "value",
    [
        "https://user:pw@idp.example/token",
        "https://user@idp.example/token",
        "user:pw@idp.example",
        "HTTPS:\\\\user:pw@idp.example",
        "https://user:pw\uff20idp.example/token",
        "ht\ttps://us\u200ber:pw@idp.example/token",
    ],
)
def test_userinfo_is_found_and_refused_in_a_token_url(value):
    assert carries_userinfo(value)
    assert token_url_problem(value)


@pytest.mark.parametrize("value", ["https://idp.example/path@x", "https://idp.example?mail=a@b", "", None, 7])
def test_an_at_sign_outside_the_authority_is_no_userinfo(value):
    assert not carries_userinfo(value)


def test_a_plain_https_token_url_is_accepted():
    assert token_url_problem("https://idp.example/realms/a@b/token") is None
