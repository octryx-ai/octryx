"""Read a pull request, its reviews and its commit's combined status from GitHub."""

from __future__ import annotations

from typing import Any
from urllib.parse import quote

from ...services.outbound_egress import CONNECTION_GITHUB
from ..context import ToolContext
from .common import connection_http_json
from .github import _github_base_url, _github_headers

_http_json = connection_http_json(CONNECTION_GITHUB)
MAX_REVIEWS = 100


async def _get(context: ToolContext, owner: str, repository: str, path: str, **params: Any) -> Any:
    url = f"{_github_base_url(context)}/repos/{quote(owner, safe='')}/{quote(repository, safe='')}{path}"
    return await _http_json("GET", url, headers=await _github_headers(context), params=params or None)


async def read_github_pull_request(
    context: ToolContext, *, owner: str, repository: str, number: str
) -> dict[str, Any]:
    return await _get(context, owner, repository, f"/pulls/{number}") or {}


async def read_github_reviews(
    context: ToolContext, *, owner: str, repository: str, number: str
) -> list[dict[str, Any]]:
    return list(await _get(context, owner, repository, f"/pulls/{number}/reviews", per_page=MAX_REVIEWS) or [])


async def read_github_build_states(context: ToolContext, *, owner: str, repository: str, commit: str) -> list[Any]:
    combined = await _get(context, owner, repository, f"/commits/{commit}/status") or {}
    # GitHub answers ``pending`` for a commit no check reported on: that is no build, not a running one.
    return [combined.get("state")] if int(combined.get("total_count") or 0) else []


__all__ = ["read_github_build_states", "read_github_pull_request", "read_github_reviews"]
