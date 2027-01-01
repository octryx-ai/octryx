"""GitHub issues as change evidence, read on the Workspace's own GitHub connection."""

# An issue is read only when the person may use the issue tool in this Workspace, the Workspace has the repository open
# for reading, and exactly one connection names that repository or its owner. The permissions are checked on every call,
# also for an issue answered from the cache. The returned text is raw: the caller screens it.

from __future__ import annotations

import logging
import re
from collections import defaultdict
from dataclasses import replace
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import CodeRepository
from app.runtime_lifecycle import PlatformRuntimeNotInstalledError, get_platform_runtime
from app.services.access_control import get_project_role_for_user
from app.services.code_intelligence.evidence_origins import repository_origins
from app.services.code_intelligence.github_issue_cache import IssueCache, Scope, Target
from app.services.code_intelligence.github_issue_reader import IssueRead, read_issues
from app.services.git_credentials.connector_secret import connector_secret_value
from app.services.github_url import PUBLIC_GITHUB_API_URL, normalize_github_api_base_url
from app.services.named_connections.contract import DEFAULT_CONNECTION_NAME, require_descriptor
from app.services.named_connections.route_plan import CONNECTION_PARAM
from app.services.named_connections.route_planner import plan_route
from app.services.named_connections.routes_model import routes_of
from app.services.named_connections.service_config import (
    ConnectionRefusalError,
    ServiceConnection,
    service_connection_config,
)
from app.services.project_resource_policy import normalize_mapping, repository_operation_policy
from app.services.repository_identity import SNAPSHOT_PROVIDER
from app.services.repository_remote import RemoteRefusedError, parse_remote
from app.services.workflow_run_contracts.actions import ToolGovernance
from app.tool_contracts.context import ToolContext

logger = logging.getLogger(__name__)

CONNECTOR = "github"
ISSUE_TOOL = "get_github_issue"  # The existing tool whose permissions decide.
MAX_ISSUES = 10  # Asked of GitHub per call; issues answered from the cache do not count.
_OWNER = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,99}")
_REPOSITORY = re.compile(r"[A-Za-z0-9._-]{1,100}")
_CACHE = IssueCache()


class _ToolRefusedError(Exception):
    pass


# ``incomplete``: an issue the person may read was left out, by the limit or because GitHub did not answer.
class GithubEvidence(dict[Target, dict[str, str]]):
    def __init__(self, found: dict[Target, dict[str, str]] | None = None, *, incomplete: bool = False) -> None:
        super().__init__(found or {})
        self.incomplete = incomplete


async def github_evidence(db: AsyncSession, user: Any, workspace: str, targets: set[Target]) -> GithubEvidence:
    wanted = sorted(target for target in targets if _valid(target))
    if not wanted or not workspace:
        return GithubEvidence()
    # All database work ends before the first request, so the time limit never interrupts a query.
    try:
        reads = await _authorized(db, str(user.id), workspace, wanted)
    except PlatformRuntimeNotInstalledError:
        logger.warning("GitHub evidence unavailable without host authorization")
        return GithubEvidence(incomplete=True)
    found: dict[Target, dict[str, str]] = {}
    waiting: list[IssueRead] = []
    incomplete = False
    for read in reads:
        if answer := _CACHE.lookup(read.scope, read.target):
            if answer.evidence:
                found[read.target] = dict(answer.evidence)
        elif _CACHE.is_paused(read.scope):
            incomplete = True
        else:
            waiting.append(read)
    if len(waiting) > MAX_ISSUES:
        logger.info("GitHub evidence is limited to %d of %d issues", MAX_ISSUES, len(waiting))
        incomplete = True
    if waiting:
        fresh, complete = await read_issues(waiting[:MAX_ISSUES], _CACHE)
        found |= fresh
        incomplete = incomplete or not complete
    return GithubEvidence(found, incomplete=incomplete)


def _valid(target: Any) -> bool:
    if not isinstance(target, tuple) or len(target) != 3:
        return False
    owner, name, number = target
    return (
        isinstance(owner, str) and _OWNER.fullmatch(owner) is not None
        and isinstance(name, str) and _REPOSITORY.fullmatch(name) is not None and name not in {".", ".."}
        and type(number) is int and 0 < number < 10**10
    )


def _key(target: Target) -> str:
    return f"{target[0]}/{target[1]}".lower()


async def _authorized(db: AsyncSession, user_id: str, workspace: str, wanted: list[Target]) -> list[IssueRead]:
    if await get_project_role_for_user(db, user_id, workspace) is None:
        return []
    approved = await _approved_repositories(db, workspace)
    wanted = [target for target in wanted if _key(target) in approved]
    if not wanted:
        return []
    context = await _tool_context(db, user_id, workspace)
    if not _tool_offered(context):
        return []
    reads = []
    try:
        for target in wanted:
            if granted := await _grant(db, context, target, approved[_key(target)]):
                connection_id, token = granted
                reads.append(IssueRead(target, Scope(user_id, workspace, connection_id), token))
    except _ToolRefusedError:
        return []
    return reads


async def _approved_repositories(db: AsyncSession, workspace: str) -> dict[str, str]:
    rows = list(await db.scalars(
        select(CodeRepository).where(CodeRepository.project_id == workspace, CodeRepository.is_active.is_(True))
    ))
    connections = {}
    origins = await repository_origins(db, workspace, rows, connections=connections)
    named: dict[str, list[CodeRepository]] = defaultdict(list)
    for row in rows:
        url, provider = origins.get(row.id, ("", ""))
        if provider not in {CONNECTOR, SNAPSHOT_PROVIDER}:
            continue
        try:
            location = parse_remote(url)
        except (RemoteRefusedError, ValueError):
            continue
        if location.hostname == "github.com":
            named[location.path.lower()].append(row)
    approved = {}
    for path, same in named.items():
        recorded = {str(normalize_mapping(row.config_json).get("connection_id") or "").strip() for row in same} - {""}
        recorded.update(connections[row.id] for row in same if row.id in connections)
        # Records of one repository that disagree approve nothing.
        if len(recorded) <= 1 and all(repository_operation_policy(row)["read"] for row in same):
            approved[path] = next(iter(recorded), "")
    return approved


async def _tool_context(db: AsyncSession, user_id: str, workspace: str) -> ToolContext:
    from app.services.mcp_extra_scope import chat_tool_project_config
    from app.services.run_capability.declared import SOURCE_WORKER_PROFILE, declared_run_capability
    from app.services.work_role_model.surfaces import chat_turn_grant
    from app.tool_contracts.capability_requirements import CAPABILITY_READ_ONLY

    config = await chat_tool_project_config(db, user_id=user_id, workspace_id=workspace)
    capability = declared_run_capability(CAPABILITY_READ_ONLY, source=SOURCE_WORKER_PROFILE)
    return ToolContext(
        user_id=user_id, project_ids=[workspace], roles=list(config.get("user_roles") or []), session_id="",
        project_config=config, db=db, run_capability=capability.tool_context_state(),
        work_role_grant=await chat_turn_grant(db, user_id=user_id, workspace_id=workspace),
    )


def _governance() -> ToolGovernance:
    governance = get_platform_runtime().workflow_actions.governance
    if governance is None:
        raise PlatformRuntimeNotInstalledError("No tool governance installed")
    return governance


# The governed checks record each refusal as the person's own denied call, and the person called no tool. These are
# the same rules without that record. They only refuse: the governed checks still decide every target.
# The host supplies the governance. Without an installed runtime this raises, so not even the cache answers.
def _tool_offered(context: ToolContext) -> bool:
    from app.services.tool_access_policy import tool_is_allowed_by_project_policy
    from app.services.work_role_model.surfaces import dispatch_refusal

    governance = _governance()
    return (
        dispatch_refusal(ISSUE_TOOL, context) is None
        and governance.is_tool_visible(ISSUE_TOOL, context.project_config)
        and tool_is_allowed_by_project_policy(ISSUE_TOOL, context.project_config)
    )


async def _tool_allowed(params: dict[str, Any], context: ToolContext) -> bool:
    from app.services.decisions.tool_dispatch import CEDAR_DENIAL_REASON
    from app.services.tool_approval.rules import tool_approval_requirement

    governance = _governance()
    # Asked first: the checks would open an approval request, and nobody waits for one here.
    if tool_approval_requirement(ISSUE_TOOL, context.project_config, params=params).required:
        return False
    refusal = await governance.run_governed_tool_checks(ISSUE_TOOL, params, context)
    if refusal is None:
        return True
    execution = refusal.get("tool_execution")
    reasons = {refusal.get("reason"), execution.get("reason") if isinstance(execution, dict) else None}
    if CEDAR_DENIAL_REASON in reasons:
        return False  # Such a policy may judge the arguments and the connection, so another target may pass.
    raise _ToolRefusedError


# The id and the token of the one connection approved for ``target``.
async def _grant(db: AsyncSession, context: ToolContext, target: Target, recorded: str) -> tuple[str, str] | None:
    owner, name, number = target
    base = context.project_config
    params = {"repository": f"{owner}/{name}", "issue_number": str(number)}
    default = routes_of(base).default_of(CONNECTOR)
    if default is not None and recorded == default.id:
        recorded = DEFAULT_CONNECTION_NAME  # The router knows this connection only by that name.
    # The tool's own plan also applies the connection's level for agent tools; the service plan does not.
    # Planned before the tool is checked: a target without a connection must not leave a recorded denial.
    if plan_route(ISSUE_TOOL, {**params, CONNECTION_PARAM: recorded}, base).refusal is not None:
        return None
    try:
        served = await service_connection_config(
            db, CONNECTOR, base=base, keys=(_key(target),), explicit_connection=recorded or None)
    except ConnectionRefusalError:
        return None
    if not _names_repository(served, _key(target)):
        return None
    if normalize_github_api_base_url(served.config.get("github_url")) != PUBLIC_GITHUB_API_URL:
        return None  # The same owner and name on an enterprise host is another repository.
    if not await _tool_allowed(params, context):
        return None
    token = await connector_secret_value(
        replace(context, project_config=served.config), connector_name=CONNECTOR, field_name="github_token")
    return (served.connection_id, token) if token else None


def _names_repository(served: ServiceConnection, key: str) -> bool:
    listed = require_descriptor(CONNECTOR).default_keys(served.config)
    if listed is None:
        # No list means unrestricted. Only a named connection got here through a binding, that of the owner.
        return served.connection_id != DEFAULT_CONNECTION_NAME
    return key in listed


__all__ = ["MAX_ISSUES", "GithubEvidence", "github_evidence"]
