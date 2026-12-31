"""Whether a source control connection may read one repository, as an explicit refusal."""

from __future__ import annotations

from dataclasses import dataclass

from ..context import ToolContext

CONNECTION_NOT_CONFIGURED = "connection_not_configured"
REPOSITORY_NOT_ALLOWED = "repository_not_allowed"


@dataclass(frozen=True, slots=True)
class AccessRefusal:
    # ``message`` names the repository, never a credential.
    code: str
    message: str


async def github_access_refusal(context: ToolContext, *, owner: str, repository: str) -> AccessRefusal | None:
    from .github import _github_token, _resolve_github_repo

    if not await _github_token(context):
        return AccessRefusal(CONNECTION_NOT_CONFIGURED, "The GitHub connection has no token.")
    if _resolve_github_repo(context, {"repository": f"{owner}/{repository}"}) == (None, None):
        return AccessRefusal(REPOSITORY_NOT_ALLOWED, f"{owner}/{repository} is not allowed on the connection.")
    return None


__all__ = ["CONNECTION_NOT_CONFIGURED", "REPOSITORY_NOT_ALLOWED", "AccessRefusal", "github_access_refusal"]
