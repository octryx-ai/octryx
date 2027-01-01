"""Where a recorded pull request lives and which connection may read it."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from sqlalchemy.ext.asyncio import AsyncSession

from app.tool_contracts.context import ToolContext

from ...models import WorkPullRequest
from ..named_connections.service_config import ConnectionRefusalError, service_connection_config
from ..project.service import get_project_config
from ..run_capability.worker_profiles import worker_tool_context_state
from ..secure_work.pull_requests.host_read import PullRequestHostError
from ..secure_work.pull_requests.host_target import connection_host, workspace_of
from ..secure_work.repositories.hosts import PullRequestSource, pull_request_source

# The context's declared class: the refresh only reads the PR.
HOST_READ_PROFILE = "pull_request_host_read"
_PR_NUMBER = re.compile(r"^\d{1,12}$")


@dataclass(slots=True)
class HostTarget:
    provider: str
    deployment: str
    owner: str
    repo: str
    number: str
    project_id: str
    connection_id: str
    context: ToolContext = field(repr=False)

    @property
    def repository(self) -> str:
        return f"{self.owner}/{self.repo}"


def _recorded_address(row: WorkPullRequest) -> tuple[PullRequestSource, str, str, str, str]:
    provider = str(row.provider or "").strip().lower()
    source = pull_request_source(provider)
    if source is None:
        raise PullRequestHostError("provider_unsupported",
                                   f"Pull requests of {provider or '(none)'} are not read from a host.")
    number = str(row.pr_id or "").strip()
    if not _PR_NUMBER.fullmatch(number):
        raise PullRequestHostError("pr_id_invalid", "The recorded pull request id is not a number.")
    owner, repo = str(row.project_key or "").strip(), str(row.repository_slug or "").strip()
    if not owner or not repo:
        raise PullRequestHostError("repository_unresolved",
                                   "The pull request record does not name its repository's owner and slug.")
    return source, provider, owner, repo, number


async def resolve_target(db: AsyncSession, row: WorkPullRequest) -> HostTarget:
    source, provider, owner, repo, number = _recorded_address(row)
    project_id = await workspace_of(db, row)
    base = await get_project_config(project_id, db)
    try:
        served = await service_connection_config(db, provider, base=base, keys=(f"{owner}/{repo}",))
    except ConnectionRefusalError as refused:
        raise PullRequestHostError("connection_refused", f"No connection may serve {owner}/{repo}: {refused}",
                                   details={"router_code": refused.code}) from None
    context = ToolContext(user_id="", project_ids=[project_id], roles=[],
                          session_id="", project_config=dict(served.config), db=db,
                          run_capability=worker_tool_context_state(HOST_READ_PROFILE))
    refusal = await source.access_refusal(context, owner=owner, repository=repo)
    if refusal is not None:
        raise PullRequestHostError(refusal.code, refusal.message)
    if connection_host(provider, served.config) != row.provider_instance:
        raise PullRequestHostError("host_mismatch", f"The connection serving {owner}/{repo} is not on the recorded "
                                                    f"host {row.provider_instance}.")
    return HostTarget(provider, source.deployment(served.config), owner, repo, number, project_id,
                      served.connection_id, context)


__all__ = ["HOST_READ_PROFILE", "HostTarget", "resolve_target"]
