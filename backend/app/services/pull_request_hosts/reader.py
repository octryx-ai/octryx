"""The host reader the runtime hands to the pull request refresh."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from ...models import WorkPullRequest
from ..secure_work.pull_requests.host_read import HostRead, PullRequestHostError
from ..secure_work.pull_requests.host_state import HostStateError
from .clients import client_for, target_error
from .target import resolve_target


async def read_pull_request_host(db: AsyncSession, row: WorkPullRequest) -> tuple[HostRead, str]:
    target = await resolve_target(db, row)
    try:
        return await client_for(target).read(target), target.connection_id
    except HostStateError as error:
        raise PullRequestHostError(error.code, error.message) from None
    except Exception as error:
        raise target_error(target, error) from None


__all__ = ["read_pull_request_host"]
