"""Modes, field tables and config readers of the Atlassian connector authentication."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from app.connector_registry import provider_modules, providers

from .oidc_client_credentials import CODE_CONNECTOR_UNAUTHORIZED, MESSAGES

BITBUCKET = "bitbucket"

MODE_CLOUD_API_TOKEN = "cloud_api_token"
MODE_BASIC = "basic"
MODE_BEARER_PAT = "bearer_pat"
MODE_OIDC_CLIENT_CREDENTIALS = "oidc_client_credentials"
AUTH_MODES = (MODE_CLOUD_API_TOKEN, MODE_BASIC, MODE_BEARER_PAT, MODE_OIDC_CLIENT_CREDENTIALS)
# Bitbucket's sign-in kinds, Server/Data Center's first (a new connection starts with the first one).
BITBUCKET_AUTH_MODES = (MODE_BASIC, MODE_BEARER_PAT, MODE_OIDC_CLIENT_CREDENTIALS, MODE_CLOUD_API_TOKEN)
BITBUCKET_CLOUD_MODES = (MODE_CLOUD_API_TOKEN,)

SCHEME_BASIC = "basic"
SCHEME_BEARER = "bearer"
SCHEME_OIDC = "oidc"

SIGNINS = provider_modules(point="connections.signin")
MODE_FIELDS = {key: f"{key}_auth_mode" for key in SIGNINS}
_MODE_FIELDS = {key: module.MODES for key, module in SIGNINS.items()}
_LABELS = {key: providers()[key].label for key in SIGNINS}
_FIELD_LABELS = {
    **{name: title for module in SIGNINS.values() for name, title in module.LABELS.items()},
    **{
        f"{product}_oidc_{key}": f"{label} OpenID Connect {name}"
        for product, label in _LABELS.items()
        for key, name in (("token_url", "token endpoint URL"), ("client_id", "client id"),
                          ("client_secret", "client secret"))
    },
}

AUTH_FAILURE_HINTS = {
    MODE_CLOUD_API_TOKEN: (
        "Use your Atlassian account email and an API token from id.atlassian.com "
        "(Atlassian Cloud mode)."
    ),
    MODE_BASIC: "Check the username and password; the server may have basic authentication disabled.",
    MODE_BEARER_PAT: (
        "Check the personal access token. For an own Server/Data Center instance use "
        "Personal access token mode; for Atlassian Cloud use Atlassian Cloud mode."
    ),
    MODE_OIDC_CLIENT_CREDENTIALS: MESSAGES[CODE_CONNECTOR_UNAUTHORIZED],
    None: (
        "Check the credentials, or choose the authentication mode: Atlassian Cloud (email and API token), "
        "username and password, or personal access token."
    ),
}


CODE_AUTH_INVALID = "atlassian_auth_invalid"
BITBUCKET_DEPLOYMENT_FIELD = "bitbucket_deployment"


class AtlassianAuthConfigError(ValueError):
    # The message names fields, never values.

    def __init__(self, message: str, *, code: str = CODE_AUTH_INVALID) -> None:
        super().__init__(message)
        self.code = code


def is_bitbucket_cloud(config: Mapping[str, Any]) -> bool:
    return str(config.get(BITBUCKET_DEPLOYMENT_FIELD) or "").strip().lower() == "cloud"


def _text(config: Mapping[str, Any], key: str) -> str:
    value = config.get(key)
    return value.strip() if isinstance(value, str) else ""


def declared_mode(connector: str, config: Mapping[str, Any]) -> str | None:
    if connector not in MODE_FIELDS:
        return None
    raw = config.get(MODE_FIELDS[connector])
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        return None
    return raw if not isinstance(raw, str) else raw.strip()
