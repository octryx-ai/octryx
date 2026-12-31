"""Read a pull request and its commit's build states from Bitbucket Server / Data Center."""

from __future__ import annotations

from typing import Any
from urllib.parse import quote

from ..context import ToolContext
from . import _bitbucket_internal_network


async def read_server_pull_request(
    context: ToolContext, *, project: str, repository: str, number: str
) -> dict[str, Any]:
    return await _bitbucket_internal_network._bitbucket_json_get(
        context,
        f"/rest/api/1.0/projects/{quote(project, safe='')}/repos/{quote(repository, safe='')}/pull-requests/{number}",
    )


async def read_server_build_states(context: ToolContext, commit: str) -> list[Any]:
    page = await _bitbucket_internal_network._bitbucket_json_get(
        context, f"/rest/build-status/1.0/commits/{quote(commit, safe='')}"
    )
    return [item.get("state") for item in (page or {}).get("values") or []]


__all__ = ["read_server_build_states", "read_server_pull_request"]
