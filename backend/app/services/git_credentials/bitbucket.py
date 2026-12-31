"""The credential of a Bitbucket connection, and the Git environment it gives for one remote of its own host."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path
from typing import Any
from urllib.parse import SplitResult, urlsplit

from ...tool_contracts.context import ToolContext
from ..connector_auth.atlassian import AtlassianCredential, resolve_credential
from ..connector_auth.atlassian_modes import BITBUCKET, SCHEME_BASIC, declared_mode, is_bitbucket_cloud
from ..connector_auth.atlassian_validation import mode_credential_fields
from ..connector_auth.oidc_client_credentials import OidcTokenError
from ..connector_auth.oidc_token_cache import access_token
from ..git_http_auth import bearer_header_env
from .connector_secret import connector_secret_value
from .repository_token import context_git_token

CLOUD_GIT_USERNAME = "x-bitbucket-api-token-auth"
CLOUD_HOSTS = frozenset({"bitbucket.org", "api.bitbucket.org"})


class CloudCredentialError(ValueError):
    # The Bitbucket Cloud connection cannot sign in; the message names fields, never values.
    pass


async def _auth_config(context: ToolContext) -> dict[str, Any]:
    config = dict(context.project_config or {})
    mode = declared_mode(BITBUCKET, config)
    if mode is None:
        return config
    fields = mode_credential_fields(BITBUCKET, mode) or ()
    for name in (name for name in fields if name.endswith(("_password", "_token", "_secret"))):
        value = await connector_secret_value(context, connector_name="bitbucket", field_name=name)
        if value:
            config[name] = value
    return config


async def bitbucket_credential(context: ToolContext) -> AtlassianCredential | None:
    return resolve_credential(BITBUCKET, await _auth_config(context))


async def cloud_account(context: ToolContext) -> tuple[str, str]:
    # The account email and API token of a Bitbucket Cloud connection.
    config = context.project_config or {}
    host = (urlsplit(str(config.get("bitbucket_url") or "").strip()).hostname or "").lower()
    if host not in CLOUD_HOSTS:  # also a project-default entry, which the named-connection check never sees
        raise CloudCredentialError("A Bitbucket Cloud connection's URL is https://bitbucket.org.")
    email = str(config.get("bitbucket_username") or "").strip()
    token = str(config.get("bitbucket_token") or "").strip()
    if email and not token:
        token = await connector_secret_value(context, connector_name="bitbucket", field_name="bitbucket_token")
    if not email or not token:
        raise CloudCredentialError("The Bitbucket Cloud connection needs the account email and its API token.")
    return email, token


def _require_connection_host(config: dict[str, Any], remote: SplitResult) -> None:
    if is_bitbucket_cloud(config):
        expected = ("https", "bitbucket.org", None)
    else:
        configured = urlsplit(str(config.get("bitbucket_url") or "").strip().rstrip("/"))
        expected = (configured.scheme.lower(), (configured.hostname or "").lower(), configured.port)
    actual = (remote.scheme.lower(), (remote.hostname or "").lower(), remote.port)
    if not expected[1] or actual != expected:
        raise ValueError("The Git remote is not this Bitbucket connection's host; no credential is sent to it.")


def _askpass_script() -> Path:
    askpass_path = Path(tempfile.gettempdir()) / "octryx-bitbucket-askpass.sh"
    askpass_path.write_text(
        "#!/bin/sh\n"
        "case \"$1\" in\n"
        "  *Username*|*username*) printf '%s\\n' \"$OCTRYX_BITBUCKET_USERNAME\" ;;\n"
        "  *Password*|*password*) printf '%s\\n' \"$OCTRYX_BITBUCKET_SECRET\" ;;\n"
        "  *) printf '\\n' ;;\n"
        "esac\n",
        encoding="utf-8",
    )
    askpass_path.chmod(0o700)
    return askpass_path


def _basic_environment(username: str, secret: str) -> dict[str, str]:
    return {
        **os.environ,
        "GIT_ASKPASS": str(_askpass_script()),
        "GIT_TERMINAL_PROMPT": "0",
        "OCTRYX_BITBUCKET_USERNAME": username,
        "OCTRYX_BITBUCKET_SECRET": secret,
    }


async def required_git_environment(context: ToolContext, remote_url: str) -> dict[str, str] | None:
    # Raises ValueError with the reason when the connection refuses this remote; None for a remote without HTTP(S).
    split = urlsplit(str(remote_url or ""))
    if split.scheme.lower() not in {"http", "https"}:
        return None
    config = context.project_config or {}
    _require_connection_host(config, split)
    if is_bitbucket_cloud(config):
        # The fixed Git user of Atlassian API tokens, never the account email.
        return _basic_environment(CLOUD_GIT_USERNAME, (await cloud_account(context))[1])
    # The repository's own Git token when the Workspace set one (Data Center: 500 on /scm/ for the OIDC token).
    repository_token = await context_git_token(context, remote_url)
    if repository_token:
        return bearer_header_env(remote_url, repository_token)
    credential = await bitbucket_credential(context)
    if credential is None:
        raise ValueError("Bitbucket credentials are required for clone/fetch/pull/push operations")
    if credential.scheme == SCHEME_BASIC:
        return _basic_environment(credential.principal, credential.secret)
    try:
        token = credential.secret if credential.oidc is None else await access_token(credential.oidc)
    except OidcTokenError as error:  # a closed code and a fixed message, never the IdP's answer
        raise ValueError(str(error)) from None
    return bearer_header_env(remote_url, token)


async def git_fetch_environment(context: ToolContext, remote_url: str) -> dict[str, str] | None:
    # None: the connection holds no credential for this remote (another host, or nothing usable is stored).
    try:
        return await required_git_environment(context, remote_url)
    except ValueError:
        return None


__all__ = [
    "CLOUD_GIT_USERNAME",
    "CLOUD_HOSTS",
    "CloudCredentialError",
    "bitbucket_credential",
    "cloud_account",
    "git_fetch_environment",
    "required_git_environment",
]
