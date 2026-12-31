"""Bitbucket Server and Cloud pull requests: their state in the recorded vocabulary and the read on a connection."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any

from app.services.connector_auth.atlassian_modes import is_bitbucket_cloud
from app.services.pull_request_hosts.clients import read_build
from app.services.pull_request_hosts.errors import error_from_status, host_error
from app.services.pull_request_hosts.target import HostTarget
from app.services.secure_work.pull_requests.host_read import HostRead, PullRequestHostError
from app.services.secure_work.pull_requests.host_state import (
    APPROVED,
    NEEDS_WORK,
    PENDING,
    STATUS_CLOSED,
    STATUS_DECLINED,
    STATUS_MERGED,
    STATUS_OPEN,
    HostPullRequest,
    HostStateError,
)
from app.services.secure_work.pull_requests.stored_types import HostReviewer, PullRequestStatus
from app.services.secure_work.work_item_values import parse_datetime

SERVER, CLOUD = "bitbucket_server", "bitbucket_cloud"
LABELS = {SERVER: "Bitbucket", CLOUD: "Bitbucket Cloud"}
SERVER_STATES = {"OPEN": STATUS_OPEN, "MERGED": STATUS_MERGED, "DECLINED": STATUS_DECLINED}
CLOUD_STATES = {**SERVER_STATES, "SUPERSEDED": STATUS_CLOSED}
_SERVER_APPROVAL = {"APPROVED": APPROVED, "NEEDS_WORK": NEEDS_WORK, "UNAPPROVED": PENDING}
_CLOUD_APPROVAL = {"approved": APPROVED, "changes_requested": NEEDS_WORK}


def _mapped(states: dict[str, PullRequestStatus], raw: Any, host: str) -> PullRequestStatus:
    key = str(raw or "").strip().upper()
    if key not in states:
        raise HostStateError("unknown_host_state", f"{host} reported the pull request state {key or '(none)'!r}.")
    return states[key]


def _epoch_ms(value: Any) -> datetime | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return datetime.fromtimestamp(value / 1000, tz=UTC).replace(tzinfo=None)


def bitbucket_server_state(pr: dict[str, Any]) -> HostPullRequest:
    reviewers: list[HostReviewer] = []
    for item in pr.get("reviewers") or []:
        user = item.get("user") or {}
        status = str(item.get("status") or ("APPROVED" if item.get("approved") else "UNAPPROVED")).upper()
        reviewers.append({"username": user.get("name") or user.get("slug"), "name": user.get("displayName"),
                          "approval": _SERVER_APPROVAL.get(status, PENDING)})
    author = (pr.get("author") or {}).get("user") or {}
    from_ref, to_ref = pr.get("fromRef") or {}, pr.get("toRef") or {}
    return HostPullRequest(
        status=_mapped(SERVER_STATES, pr.get("state"), LABELS[SERVER]),
        title=pr.get("title"), source_branch=from_ref.get("displayId"), target_branch=to_ref.get("displayId"),
        url=str(((pr.get("links") or {}).get("self") or [{}])[0].get("href") or "") or None,
        head_commit=from_ref.get("latestCommit"),
        author={"username": author.get("name"), "name": author.get("displayName")} if author else {},
        reviewers=reviewers, source_created_at=_epoch_ms(pr.get("createdDate")),
        source_updated_at=_epoch_ms(pr.get("updatedDate")), host_state=str(pr.get("state") or ""),
    )


def bitbucket_cloud_state(pr: dict[str, Any]) -> HostPullRequest:
    reviewers: list[HostReviewer] = []
    for item in pr.get("participants") or []:
        if item.get("role") != "REVIEWER":
            continue
        user = item.get("user") or {}
        state = str(item.get("state") or "").lower()
        approval = APPROVED if item.get("approved") else _CLOUD_APPROVAL.get(state, PENDING)
        reviewers.append({"username": user.get("nickname") or user.get("account_id"), "name": user.get("display_name"),
                          "account_id": user.get("account_id"), "approval": approval})
    author = pr.get("author") or {}
    source, destination = pr.get("source") or {}, pr.get("destination") or {}
    return HostPullRequest(
        status=_mapped(CLOUD_STATES, pr.get("state"), LABELS[CLOUD]),
        title=pr.get("title"), source_branch=(source.get("branch") or {}).get("name"),
        target_branch=(destination.get("branch") or {}).get("name"),
        url=str(((pr.get("links") or {}).get("html") or {}).get("href") or "") or None,
        head_commit=(source.get("commit") or {}).get("hash"),
        author={"username": author.get("nickname"), "name": author.get("display_name"),
                "account_id": author.get("account_id")} if author else {},
        reviewers=reviewers, source_created_at=parse_datetime(pr.get("created_on")),
        source_updated_at=parse_datetime(pr.get("updated_on")), host_state=str(pr.get("state") or ""),
    )


def bitbucket_error(error: BaseException, host: str) -> PullRequestHostError:
    from app.tools.bitbucket_impl.cloud_errors import CloudApiError

    if not isinstance(error, CloudApiError):
        return host_error(error, host)
    if error.status == 0:
        return PullRequestHostError("connection_not_configured", error.message)
    mapped = error_from_status(error.status, host)
    return PullRequestHostError(mapped.code, f"{mapped.message} {error.message}".strip(), status_code=error.status)


class BitbucketServerHost:
    async def read(self, target: HostTarget) -> HostRead:
        from app.tools.bitbucket_impl.server_pull_request_reads import (
            read_server_build_states,
            read_server_pull_request,
        )

        mapped = bitbucket_server_state(await read_server_pull_request(
            target.context, project=target.owner, repository=target.repo, number=target.number))
        if not mapped.head_commit:
            return HostRead(mapped)

        async def states() -> list[Any]:
            return await read_server_build_states(target.context, mapped.head_commit)

        return HostRead(mapped, *await read_build(states, lambda error: bitbucket_error(error, LABELS[SERVER])))


class BitbucketCloudHost:
    async def read(self, target: HostTarget) -> HostRead:
        from app.tools.bitbucket_impl.cloud_pull_request_reads import read_cloud_build_states, read_cloud_pull_request

        mapped = bitbucket_cloud_state(await read_cloud_pull_request(
            target.context, workspace=target.owner, repository=target.repo, number=target.number))
        if not mapped.head_commit:
            return HostRead(mapped)

        async def states() -> list[Any]:
            return await read_cloud_build_states(
                target.context, workspace=target.owner, repository=target.repo, commit=mapped.head_commit)

        return HostRead(mapped, *await read_build(states, lambda error: bitbucket_error(error, LABELS[CLOUD])))


_CLIENTS = {SERVER: BitbucketServerHost(), CLOUD: BitbucketCloudHost()}


class BitbucketPullRequests:
    def deployment(self, config: Mapping[str, Any]) -> str:
        return CLOUD if is_bitbucket_cloud(config) else SERVER

    def label(self, deployment: str) -> str:
        return LABELS[deployment]

    def client(self, deployment: str) -> BitbucketServerHost | BitbucketCloudHost:
        return _CLIENTS[deployment]

    async def access_refusal(self, context: Any, *, owner: str, repository: str) -> Any | None:
        from app.tools.bitbucket_impl.repository_access import bitbucket_access_refusal

        return bitbucket_access_refusal(context, project=owner, repository=repository)

    def host_error(self, error: BaseException, host: str) -> PullRequestHostError:
        return bitbucket_error(error, host)


SOURCE = BitbucketPullRequests()

__all__ = ["SOURCE", "BitbucketCloudHost", "BitbucketPullRequests", "BitbucketServerHost", "bitbucket_cloud_state",
           "bitbucket_error", "bitbucket_server_state"]
