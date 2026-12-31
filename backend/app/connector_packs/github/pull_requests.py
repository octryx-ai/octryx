"""GitHub pull requests: their state in the recorded vocabulary and the read on a resolved connection."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from app.services.pull_request_hosts.clients import read_build
from app.services.pull_request_hosts.errors import host_error
from app.services.pull_request_hosts.target import HostTarget
from app.services.secure_work.pull_requests.host_read import HostRead, PullRequestHostError
from app.services.secure_work.pull_requests.host_state import (
    APPROVED,
    CHANGES_REQUESTED,
    COMMENTED,
    PENDING,
    STATUS_CLOSED,
    STATUS_MERGED,
    STATUS_OPEN,
    HostPullRequest,
    HostStateError,
)
from app.services.secure_work.work_item_values import parse_datetime

DEPLOYMENT = "github"
LABEL = "GitHub"
_REVIEW = {"APPROVED": APPROVED, "CHANGES_REQUESTED": CHANGES_REQUESTED, "COMMENTED": COMMENTED, "DISMISSED": PENDING}


def github_state(pr: dict[str, Any], reviews: list[dict[str, Any]]) -> HostPullRequest:
    state = str(pr.get("state") or "").strip().lower()
    if state == "open":
        status = STATUS_OPEN
    elif state == "closed":
        status = STATUS_MERGED if (pr.get("merged") is True or pr.get("merged_at")) else STATUS_CLOSED
    else:
        raise HostStateError("unknown_host_state", f"GitHub reported the pull request state {state or '(none)'!r}.")
    latest: dict[str, str] = {}
    for review in reviews:  # GitHub lists reviews oldest first: the newest one per reviewer decides
        login = str((review.get("user") or {}).get("login") or "")
        if login and str(review.get("state") or "").upper() in _REVIEW:
            latest[login] = _REVIEW[str(review["state"]).upper()]
    requested = [str(item.get("login") or "") for item in pr.get("requested_reviewers") or []]
    reviewers = [{"username": login, "name": login,
                  "approval": PENDING if login in requested else latest.get(login, PENDING)}
                 for login in dict.fromkeys([*requested, *latest]) if login]
    user = pr.get("user") or {}
    return HostPullRequest(
        status=status, title=pr.get("title"), source_branch=(pr.get("head") or {}).get("ref"),
        target_branch=(pr.get("base") or {}).get("ref"), url=pr.get("html_url"),
        head_commit=(pr.get("head") or {}).get("sha"),
        author={"username": user.get("login"), "name": user.get("login")} if user else {},
        reviewers=reviewers, source_created_at=parse_datetime(pr.get("created_at")),
        source_updated_at=parse_datetime(pr.get("updated_at")), host_state=state,
    )


class GitHubHost:
    async def read(self, target: HostTarget) -> HostRead:
        from app.tools.connectors.github_pull_request_reads import (
            read_github_build_states,
            read_github_pull_request,
            read_github_reviews,
        )

        address = {"owner": target.owner, "repository": target.repo}
        pull = await read_github_pull_request(target.context, **address, number=target.number)
        reviews = await read_github_reviews(target.context, **address, number=target.number)
        mapped = github_state(pull, reviews)
        if not mapped.head_commit:
            return HostRead(mapped)

        async def states() -> list[Any]:
            return await read_github_build_states(target.context, **address, commit=mapped.head_commit)

        return HostRead(mapped, *await read_build(states, lambda error: host_error(error, LABEL)))


class GitHubPullRequests:
    def deployment(self, config: Mapping[str, Any]) -> str:
        return DEPLOYMENT

    def label(self, deployment: str) -> str:
        return LABEL

    def client(self, deployment: str) -> GitHubHost:
        return GitHubHost()

    async def access_refusal(self, context: Any, *, owner: str, repository: str) -> Any | None:
        from app.tools.connectors.repository_access import github_access_refusal

        return await github_access_refusal(context, owner=owner, repository=repository)

    def host_error(self, error: BaseException, host: str) -> PullRequestHostError:
        return host_error(error, host)


SOURCE = GitHubPullRequests()

__all__ = ["SOURCE", "GitHubHost", "GitHubPullRequests", "github_state"]
