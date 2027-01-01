"""Fields of a connection unit as the connector preset declares them."""

from __future__ import annotations

from app.connector_registry import providers

from ...connector_auth.oidc_client_credentials import CLIENT_AUTH_METHODS
from ...tool_config.connection_fields import (
    auth_mode_fields,
    oidc_option_fields,
    principal_fields,
    secret_fields,
    target_fields,
)
from ..descriptor import Field

# The usual label of a product's own token; a pack whose product calls it otherwise passes its own.
_TOKEN = "API token or personal access token"

# By the key without its product prefix: (position in the form, label).
_PLAIN: dict[str, tuple[int, str]] = {
    "url": (0, "{product} URL"),
    "auth_mode": (1, "Authentication"),
    "email": (2, "Account email"),
    "username": (2, "Username"),
    "password": (3, "Password"),
    "token": (4, ""),
    "oidc_token_url": (5, "OpenID Connect token endpoint URL"),
    "token_url": (5, "Token endpoint URL"),
    "oidc_client_id": (6, "Client id"),
    "client_id": (6, "Client id"),
    "oidc_client_secret": (7, "Client secret"),
    "client_secret": (7, "Client secret"),
    "oidc_scope": (8, "Scope (optional)"),
    "oauth_scope": (8, "Scope (optional)"),
    "oidc_audience": (9, "Audience (optional)"),
    "oidc_client_auth": (10, "Client authentication (optional)"),
}
_LAST = 99


def _suffix(tool_name: str, name: str) -> str:
    prefix = f"{tool_name}_"
    return name[len(prefix):] if name.startswith(prefix) else name


def _product(tool_name: str) -> str:
    provider = providers().get(tool_name)
    return provider.label if provider is not None else tool_name.capitalize()


def _label(tool_name: str, name: str, token_label: str) -> str:
    suffix = _suffix(tool_name, name)
    if suffix == "token":
        return token_label
    plain = _PLAIN.get(suffix)
    if plain is not None:
        return plain[1].format(product=_product(tool_name))
    return suffix.replace("_", " ").strip().capitalize()


def _position(tool_name: str, field: Field) -> int:
    return _PLAIN.get(_suffix(tool_name, field.name), (_LAST, ""))[0]


def preset_unit(tool_name: str, *, token_label: str = _TOKEN) -> tuple[Field, ...]:
    def unit_field(name: str, kind: str) -> Field:
        label = _label(tool_name, name, token_label)
        if _suffix(tool_name, name) == "oidc_client_auth":
            # A closed choice (oidc_client_credentials.CLIENT_AUTH_METHODS); empty means client_secret_post.
            return Field(name, label, kind="select", options=CLIENT_AUTH_METHODS)
        return Field(name, label, kind=kind)

    fields = [unit_field(name, "url" if name.endswith("_url") else "text") for name in target_fields(tool_name)]
    fields += [unit_field(name, "select") for name in auth_mode_fields(tool_name)]
    fields += [unit_field(name, "text") for name in (*principal_fields(tool_name), *oidc_option_fields(tool_name))]
    fields += [unit_field(name, "secret") for name in secret_fields(tool_name)]
    return tuple(sorted(fields, key=lambda field: _position(tool_name, field)))


__all__ = ["preset_unit"]
