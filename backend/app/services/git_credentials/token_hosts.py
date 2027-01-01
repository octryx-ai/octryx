"""The Git environment of a GitHub or GitLab connection, which signs in with one token."""

from __future__ import annotations

import os

from ...tool_contracts.context import ToolContext
from .askpass import askpass_script
from .connector_secret import connector_secret_value

GITHUB_GIT_USERNAME = "x-access-token"
GITLAB_GIT_USERNAME = "oauth2"


def _token_environment(provider: str, username: str, token: str) -> dict[str, str]:
    askpass_path = askpass_script(provider, username)  # one script, no secret in it; never a folder per call
    return {
        **os.environ,
        "GIT_ASKPASS": str(askpass_path),
        "GIT_TERMINAL_PROMPT": "0",
        f"OCTRYX_{provider}_USERNAME": username,
        f"OCTRYX_{provider}_SECRET": token,
    }


def github_git_environment(token: str) -> dict[str, str]:
    return _token_environment("GITHUB", GITHUB_GIT_USERNAME, token)


def gitlab_git_environment(token: str) -> dict[str, str]:
    return _token_environment("GITLAB", GITLAB_GIT_USERNAME, token)


async def github_git_auth_env_async(context: ToolContext) -> dict[str, str] | None:
    token = await connector_secret_value(context, connector_name="github", field_name="github_token")
    return github_git_environment(token) if token else None


async def gitlab_git_auth_env_async(context: ToolContext) -> dict[str, str] | None:
    token = await connector_secret_value(context, connector_name="gitlab", field_name="gitlab_token")
    return gitlab_git_environment(token) if token else None


__all__ = [
    "github_git_auth_env_async",
    "github_git_environment",
    "gitlab_git_auth_env_async",
    "gitlab_git_environment",
]
