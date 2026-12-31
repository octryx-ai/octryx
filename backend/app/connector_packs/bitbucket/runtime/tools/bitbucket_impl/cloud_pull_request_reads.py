"""Read a pull request and its commit's build states from Bitbucket Cloud."""

from __future__ import annotations

from typing import Any

from ..context import ToolContext
from ._bitbucket_cloud import cloud_request, repo_path
from ._bitbucket_cloud_ops import build_statuses


async def read_cloud_pull_request(
    context: ToolContext, *, workspace: str, repository: str, number: str
) -> dict[str, Any]:
    return await cloud_request(context, "GET", f"{repo_path(workspace, repository)}/pullrequests/{number}") or {}


async def read_cloud_build_states(context: ToolContext, *, workspace: str, repository: str, commit: str) -> list[Any]:
    return [item.get("state") for item in await build_statuses(context, workspace, repository, commit)]


__all__ = ["read_cloud_build_states", "read_cloud_pull_request"]
