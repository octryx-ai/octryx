"""Save-time validation and failure hints of the Atlassian connector authentication."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from .atlassian_modes import (
    _FIELD_LABELS,
    _LABELS,
    _MODE_FIELDS,
    AUTH_FAILURE_HINTS,
    AUTH_MODES,
    BITBUCKET,
    BITBUCKET_CLOUD_MODES,
    CODE_AUTH_INVALID,
    MODE_BASIC,
    MODE_BEARER_PAT,
    MODE_CLOUD_API_TOKEN,
    MODE_FIELDS,
    MODE_OIDC_CLIENT_CREDENTIALS,
    SIGNINS,
    AtlassianAuthConfigError,
    _text,
    declared_mode,
    is_bitbucket_cloud,
)
from .oidc_client_credentials import CODE_TOKEN_URL_INVALID, MESSAGES, config_problems, product_fields


def _present(config: Mapping[str, Any], key: str) -> bool:
    return bool(_text(config, key) or _text(config, f"{key}_secret_ref"))


def mode_credential_fields(connector: str, mode: object) -> tuple[str, ...] | None:
    fields = _MODE_FIELDS.get(connector, {}).get(mode) if isinstance(mode, str) else None
    return None if fields is None else tuple(key for key in fields if key)


def missing_fields(connector: str, mode: str, config: Mapping[str, Any]) -> list[str]:
    principal_key, secret_key = _MODE_FIELDS[connector][mode]
    keys = [key for key in (principal_key, secret_key) if key]
    return [key for key in keys if not _present(config, key)]


def validate_auth_config(connector: str, config: Mapping[str, Any]) -> None:
    from app.connector_registry import providers, resolve

    spec = providers().get(connector)
    if spec and spec.validate_auth:
        resolve(spec.validate_auth)(config)
        return
    if connector not in MODE_FIELDS:
        return
    product = SIGNINS[connector]
    url = config.get(f"{connector}_url")
    if isinstance(url, str) and hasattr(product, "url_problem"):
        problem = product.url_problem(url)
        if problem:
            raise AtlassianAuthConfigError(problem, code=product.URL_ERROR)
    mode = declared_mode(connector, config)
    if mode is None:
        _refuse_credentials_without_mode(connector, config)
        return
    if not isinstance(mode, str) or mode not in AUTH_MODES:
        raise AtlassianAuthConfigError(
            f"{MODE_FIELDS[connector]} must be one of: {', '.join(AUTH_MODES)}."
        )
    if connector == BITBUCKET and is_bitbucket_cloud(config) and mode not in BITBUCKET_CLOUD_MODES:
        raise AtlassianAuthConfigError(
            "Bitbucket Cloud signs in with the Atlassian account email and an API token: bitbucket_auth_mode "
            f"must be {MODE_CLOUD_API_TOKEN} or empty (OpenID Connect, personal access tokens and passwords are "
            "for Bitbucket Server/Data Center)."
        )
    if mode == MODE_OIDC_CLIENT_CREDENTIALS:
        problems = config_problems(config, product_fields(connector), present=lambda key: _present(config, key))
        if problems:
            text = "; ".join(problem.rstrip(".") for problem in problems)
            code = CODE_TOKEN_URL_INVALID if MESSAGES[CODE_TOKEN_URL_INVALID].rstrip(".") in text else CODE_AUTH_INVALID
            raise AtlassianAuthConfigError(f"{_LABELS[connector]} {_mode_label(mode)}: {text}.", code=code)
        return
    missing = missing_fields(connector, mode, config)
    if missing:
        names = ", ".join(_FIELD_LABELS[key] for key in missing)
        raise AtlassianAuthConfigError(f"{_LABELS[connector]} {_mode_label(mode)} needs: {names}.")


def _refuse_credentials_without_mode(connector: str, config: Mapping[str, Any]) -> None:
    # Bitbucket Cloud has one sign-in and needs no mode.
    if connector == BITBUCKET and is_bitbucket_cloud(config):
        return
    fields = {key for pair in _MODE_FIELDS[connector].values() for key in pair if key}
    if any(_present(config, key) for key in sorted(fields)):
        raise AtlassianAuthConfigError(
            f"{_LABELS[connector]} credentials need {MODE_FIELDS[connector]}: one of {', '.join(AUTH_MODES)}."
        )


def _mode_label(mode: str) -> str:
    return {
        MODE_CLOUD_API_TOKEN: "Atlassian Cloud (email and API token)",
        MODE_BASIC: "username and password",
        MODE_BEARER_PAT: "personal access token",
        MODE_OIDC_CLIENT_CREDENTIALS: "OpenID Connect client credentials",
    }[mode]


def auth_failure_hint(connector: str, config: Mapping[str, Any]) -> str:
    mode = declared_mode(connector, config)
    return AUTH_FAILURE_HINTS.get(mode if isinstance(mode, str) else None, AUTH_FAILURE_HINTS[None])
