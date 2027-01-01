"""Bitbucket: named connections per instance or technical user, bound to repositories."""

from __future__ import annotations

from typing import Any
from urllib.parse import urlsplit

from app.services.connector_auth.atlassian import resolve_credential
from app.services.connector_auth.atlassian_modes import (
    BITBUCKET,
    BITBUCKET_AUTH_MODES,
    AtlassianAuthConfigError,
    declared_mode,
)
from app.services.connector_auth.atlassian_validation import validate_auth_config
from app.services.connector_auth.oidc_client_credentials import CLIENT_AUTH_METHODS
from app.services.named_connections.descriptor import (
    CASE_LOWER,
    UNSCOPED_SINGLE,
    Allowlist,
    Binding,
    ConnectorDescriptor,
    Field,
    UnitIncompleteError,
    present,
    require_fields,
)
from app.services.named_connections.repository_unit import SEGMENT, resolved, text, unavailable

DEPLOYMENT = "bitbucket_deployment"
# The sign-in form whose fields depend on where Bitbucket runs (frontend authFields.ts).
FORM = "bitbucket_auth"
DEPLOYMENT_DATACENTER, DEPLOYMENT_CLOUD = "datacenter", "cloud"
CLOUD_HOSTS = frozenset({"bitbucket.org", "api.bitbucket.org"})


def _repository_keys(tool_name: str, params: dict) -> tuple[str, ...]:
    project, repo = text(params.get("project_key")), text(params.get("repo_slug"))
    return (f"{project}/{repo}",) if project and repo else ()


def _rule_key(entry: Any) -> str:
    if isinstance(entry, dict):
        project = str(entry.get("project_key") or entry.get("project") or "").strip()
        repo = str(entry.get("repo_slug") or entry.get("slug") or "").strip()
        return f"{project}/{repo}" if project and repo else ""
    return str(entry or "").strip()


def _entry(key: str) -> dict[str, Any]:
    project, repo = key.split("/", 1)
    return {"project_key": project.upper(), "repo_slug": repo, "enabled": True}


def _complete(config: dict) -> None:
    require_fields(config, "bitbucket_url")
    deployment = text(config.get(DEPLOYMENT)) or DEPLOYMENT_DATACENTER
    if deployment not in (DEPLOYMENT_DATACENTER, DEPLOYMENT_CLOUD):
        raise UnitIncompleteError("connection_invalid", "bitbucket_deployment is cloud or datacenter.")
    try:  # the mode: closed set, its own principal and secret, Cloud only with cloud_api_token
        validate_auth_config(BITBUCKET, config)
    except AtlassianAuthConfigError as exc:
        raise UnitIncompleteError(exc.code, str(exc)) from None
    if deployment == DEPLOYMENT_CLOUD:
        if (urlsplit(text(config.get("bitbucket_url"))).hostname or "").lower() not in CLOUD_HOSTS:
            raise UnitIncompleteError(
                "connection_invalid", "A Bitbucket Cloud connection's URL is https://bitbucket.org.")
        if not (present(config, "bitbucket_username") and present(config, "bitbucket_token")):
            raise UnitIncompleteError(
                "connection_invalid",
                "A Bitbucket Cloud connection needs the Atlassian account email (bitbucket_username) and an "
                "Atlassian API token with Bitbucket scopes (bitbucket_token).",
            )
        return
    if declared_mode(BITBUCKET, config) is None:
        raise UnitIncompleteError(
            "connection_invalid",
            "An own connection needs bitbucket_auth_mode and the credential of that sign-in.",
        )


def _guard(config: dict) -> None:
    if text(config.get(DEPLOYMENT)) == DEPLOYMENT_CLOUD:
        if not resolved(config, "bitbucket_url"):
            raise unavailable("its URL or credential is not available (no anonymous call).")
        if not (resolved(config, "bitbucket_username") and resolved(config, "bitbucket_token")):
            raise unavailable("a Bitbucket Cloud call needs the account email and its API token.")
        return
    if not (resolved(config, "bitbucket_url") and resolve_credential(BITBUCKET, config) is not None):
        raise unavailable("its URL or credential is not available (no anonymous call).")


DESCRIPTOR = ConnectorDescriptor(
    connector="bitbucket",
    binding=Binding("repository", "Repositories", rf"{SEGMENT}/{SEGMENT}", CASE_LOWER,
                    "PROJECT/repo-1, PROJECT/repo-2"),
    fields=(
        # The options read "Server / Data Center" and "Bitbucket Cloud" in the form (frontend authFields.ts).
        Field(DEPLOYMENT, "Where Bitbucket runs", kind="select",
              options=(DEPLOYMENT_DATACENTER, DEPLOYMENT_CLOUD)),
        Field("bitbucket_url", "Bitbucket URL", kind="url", required=True,
              placeholder="https://bitbucket.example.com"),
        Field("bitbucket_auth_mode", "Authentication", kind="select", options=BITBUCKET_AUTH_MODES),
        Field("bitbucket_username", "Username"),
        Field("bitbucket_password", "Password", kind="secret"),
        Field("bitbucket_token", "HTTP access token", kind="secret"),
        Field("bitbucket_oidc_token_url", "OpenID Connect token endpoint URL", kind="url",
              placeholder="https://idp.example.com/oauth2/token"),
        Field("bitbucket_oidc_client_id", "Client id"),
        Field("bitbucket_oidc_client_secret", "Client secret", kind="secret"),
        Field("bitbucket_oidc_scope", "Scope (optional)"),
        Field("bitbucket_oidc_audience", "Audience (optional)"),
        Field("bitbucket_oidc_client_auth", "Client authentication (optional)", kind="select",
              options=CLIENT_AUTH_METHODS),
    ),
    usable_field="bitbucket_url",
    request_keys=_repository_keys,
    allowlist=Allowlist("bitbucket_allowed_repos", serves_unlisted=False, rule_key=_rule_key, entry=_entry),
    unscoped=UNSCOPED_SINGLE,
    tool_names=frozenset({"search_bitbucket_users", "update_bitbucket_pull_request", "get_bitbucket_build_statuses",
                          "add_bitbucket_pull_request_comment", "list_bitbucket_pull_request_heads",
                          "post_bitbucket_pull_request_review"}),
    complete=_complete,
    runtime_guard=_guard,
    form=FORM,
)

__all__ = ["DESCRIPTOR"]
