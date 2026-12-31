"""The recorded ``WorkPullRequest`` vocabulary a provider maps its host's pull request onto."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from .stored_types import BuildStatus, HostAuthor, HostReviewer, NoHostAuthor, PullRequestStatus

STATUS_OPEN, STATUS_MERGED, STATUS_DECLINED, STATUS_CLOSED = "open", "merged", "declined", "closed"
APPROVED, NEEDS_WORK, CHANGES_REQUESTED, COMMENTED, PENDING = (
    "approved", "needs_work", "changes_requested", "commented", "pending")
BUILD_FAILED, BUILD_IN_PROGRESS, BUILD_STOPPED, BUILD_SUCCESSFUL = "failed", "in_progress", "stopped", "successful"
_BUILD_STATES = {"FAILED": BUILD_FAILED, "ERROR": BUILD_FAILED, "FAILURE": BUILD_FAILED,
                 "INPROGRESS": BUILD_IN_PROGRESS, "IN_PROGRESS": BUILD_IN_PROGRESS, "PENDING": BUILD_IN_PROGRESS,
                 "STOPPED": BUILD_STOPPED, "CANCELLED": BUILD_STOPPED,
                 "SUCCESSFUL": BUILD_SUCCESSFUL, "SUCCESS": BUILD_SUCCESSFUL}


class HostStateError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(slots=True)
class HostPullRequest:
    status: PullRequestStatus
    title: str | None = None
    source_branch: str | None = None
    target_branch: str | None = None
    url: str | None = None
    head_commit: str | None = None
    author: HostAuthor | NoHostAuthor = field(default_factory=dict)
    reviewers: list[HostReviewer] = field(default_factory=list)
    source_created_at: datetime | None = None
    source_updated_at: datetime | None = None
    host_state: str = ""

    @property
    def approvals(self) -> list[HostReviewer]:
        return [dict(item) for item in self.reviewers if item.get("approval") == APPROVED]


def aggregate_build_status(states: list[Any]) -> BuildStatus | None:
    mapped = [_BUILD_STATES.get(str(item or "").strip().upper()) for item in states]
    if not mapped:
        return None
    for outcome in (BUILD_FAILED, BUILD_IN_PROGRESS, BUILD_STOPPED):
        if outcome in mapped:
            return outcome
    if all(item == BUILD_SUCCESSFUL for item in mapped):
        return BUILD_SUCCESSFUL
    raise HostStateError("unknown_build_state", "The host reported a build state the mapping does not know.")


__all__ = ["HostPullRequest", "HostStateError", "STATUS_CLOSED", "STATUS_DECLINED", "STATUS_MERGED", "STATUS_OPEN",
           "aggregate_build_status"]
