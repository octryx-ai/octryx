"""The Source Sync reason of a failed client credentials grant (``connector_auth.oidc_client_credentials``). Never
the identity provider's answer."""

from __future__ import annotations

from ....connector_auth.oidc_client_credentials import (
    CODE_INVALID_CLIENT,
    CODE_TOKEN_ENDPOINT_UNREACHABLE,
    CODE_TOKEN_URL_INVALID,
    CODE_UNAUTHORIZED_CLIENT,
    OidcTokenError,
)
from .contract import (
    REASON_CONNECTION_NOT_CONFIGURED,
    REASON_EGRESS_REFUSED,
    REASON_SOURCE_CONTRACT_VIOLATION,
    REASON_SOURCE_UNAUTHORIZED,
    REASON_SOURCE_UNAVAILABLE,
)

_OAUTH_REFUSALS = ("oauth_invalid_client", "oauth_invalid_grant", "oauth_unauthorized_client")  # also password grant


def reason_for_token_error(error: OidcTokenError) -> str:
    if error.egress_refused:
        return REASON_EGRESS_REFUSED
    if error.code in (CODE_INVALID_CLIENT, CODE_UNAUTHORIZED_CLIENT, *_OAUTH_REFUSALS):
        return REASON_SOURCE_UNAUTHORIZED
    if error.code == CODE_TOKEN_ENDPOINT_UNREACHABLE:
        return REASON_SOURCE_UNAVAILABLE
    if error.code == CODE_TOKEN_URL_INVALID:
        return REASON_CONNECTION_NOT_CONFIGURED
    if error.http_status is not None and 400 <= error.http_status < 500:
        return REASON_SOURCE_UNAUTHORIZED
    return REASON_SOURCE_CONTRACT_VIOLATION  # a redirect or no usable token


__all__ = ["reason_for_token_error"]
