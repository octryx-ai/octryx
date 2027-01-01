"""What a pull request refresh needs from a host read; the runtime wiring supplies the reader."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

from sqlalchemy.ext.asyncio import AsyncSession

from ....models import WorkPullRequest
from .host_state import HostPullRequest
from .stored_types import BuildStatus

MAX_ERROR_CHARS = 300


class PullRequestHostError(Exception):
    # ``message`` is bounded and credential-free.
    def __init__(self, code: str, message: str, *, status_code: int | None = None,
                 details: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message[:MAX_ERROR_CHARS]
        self.status_code = status_code
        self.details = dict(details or {})


@dataclass(slots=True)
class HostRead:
    pull_request: HostPullRequest
    build_status: BuildStatus | None = None
    build_error: PullRequestHostError | None = None


class ReadPullRequestHost(Protocol):
    # Answers the read and the id of the connection that served it; every failure is a PullRequestHostError.
    async def __call__(self, db: AsyncSession, row: WorkPullRequest) -> tuple[HostRead, str]: ...


__all__ = ["HostRead", "PullRequestHostError", "ReadPullRequestHost"]
