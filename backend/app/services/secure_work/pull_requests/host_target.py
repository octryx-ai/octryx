"""The Workspace and the host a recorded pull request belongs to."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ....models import WorkPullRequest
from ..repositories.hosts import repository_host
from .host_read import PullRequestHostError
from .record_identity import in_item_workspace


async def workspace_of(db: AsyncSession, row: WorkPullRequest) -> str:
    bound = await db.scalar(select(WorkPullRequest.scope_key).where(WorkPullRequest.id == row.id, in_item_workspace()))
    if not bound:
        raise PullRequestHostError("record_out_of_scope",
                                   "The pull request record is not bound to its Work Item's Workspace.")
    return str(bound)


def connection_host(provider: str, config: dict[str, Any]) -> str:
    # Empty for a provider that is not installed: it equals no recorded host.
    host = repository_host(provider)
    return host.web_host(config) if host is not None else ""


__all__ = ["connection_host", "workspace_of"]
