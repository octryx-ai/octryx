"""The installed provider's client for a resolved pull request target (read only)."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any, Protocol

from ..secure_work.pull_requests.host_read import HostRead, PullRequestHostError
from ..secure_work.pull_requests.host_state import HostStateError, aggregate_build_status
from ..secure_work.pull_requests.stored_types import BuildStatus
from ..secure_work.repositories.hosts import PullRequestSource, pull_request_source
from .target import HostTarget


class PullRequestHost(Protocol):
    async def read(self, target: HostTarget) -> HostRead: ...


async def read_build(
    read_states: Callable[[], Awaitable[list[Any]]], as_host_error: Callable[[BaseException], PullRequestHostError],
) -> tuple[BuildStatus | None, PullRequestHostError | None]:
    try:
        return aggregate_build_status(await read_states()), None
    except HostStateError as error:
        return None, PullRequestHostError(error.code, error.message)
    except Exception as error:  # the build read is optional: its failure is reported, the PR read stands
        return None, as_host_error(error)


def _source(target: HostTarget) -> PullRequestSource:
    source = pull_request_source(target.provider)
    if source is None:
        raise PullRequestHostError("provider_unsupported",
                                   f"Pull requests of {target.provider or '(none)'} are not read from a host.")
    return source


def client_for(target: HostTarget) -> PullRequestHost:
    return _source(target).client(target.deployment)


def target_error(target: HostTarget, error: BaseException) -> Exception:
    source = _source(target)
    return source.host_error(error, source.label(target.deployment))


__all__ = ["PullRequestHost", "client_for", "read_build", "target_error"]
