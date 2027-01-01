"""The stored Git token of one Bitbucket Data Center repository of a Workspace: where it is kept and how it is read."""

from __future__ import annotations

import logging

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import RepositoryGitToken
from ...tool_contracts.context import ToolContext
from ..registered_repositories import RepositoryIdentity, identity_of_remote
from ..secret import get_secret_value

logger = logging.getLogger(__name__)

SECRET_TOOL_NAME = "repository_git_token"


def repository_key(identity: RepositoryIdentity) -> str:
    return f"bitbucket:{identity.path}"


def secret_field(row_id: str) -> str:
    return f"git_token:{row_id}"


async def git_token_row(db: AsyncSession, project_id: str, repository: RepositoryIdentity) -> RepositoryGitToken | None:
    return (await db.execute(select(RepositoryGitToken).where(
        RepositoryGitToken.project_id == project_id,
        RepositoryGitToken.host_base == repository.base,
        RepositoryGitToken.repository_key == repository_key(repository),
    ))).scalar_one_or_none()


async def usable_git_token(
    db: AsyncSession, project_id: str | None, repository: RepositoryIdentity | None
) -> str | None:
    # Only the secret service decrypts; nothing is logged.
    if not project_id or repository is None:
        return None
    row = await git_token_row(db, project_id, repository)
    if row is None:
        return None
    value = await get_secret_value(db, secret_id=row.secret_id, expected_tool_name=SECRET_TOOL_NAME,
                                   expected_field_name=secret_field(row.id), expected_project_id=project_id,
                                   purpose="knowledge.repository_git_token")
    if not value:
        logger.warning("Repository Git token not usable (revoked or expired): workspace=%s repository=%s",
                       project_id, repository_key(repository))
        return None
    return value


def _workspace(context: ToolContext) -> str | None:
    session_workspace = str((context.project_config or {}).get("project_id") or "").strip()
    if session_workspace:
        return session_workspace
    workspaces = list(dict.fromkeys(str(item or "").strip() for item in context.project_ids or []
                                    if str(item or "").strip()))
    return workspaces[0] if len(workspaces) == 1 else None


async def context_git_token(context: ToolContext, remote_url: str) -> str | None:
    db = getattr(context, "db", None)
    workspace = _workspace(context)
    if db is None or workspace is None:
        return None
    base = str((context.project_config or {}).get("bitbucket_url") or "").strip().rstrip("/")
    return await usable_git_token(db, workspace, identity_of_remote(remote_url, base))


__all__ = [
    "SECRET_TOOL_NAME",
    "context_git_token",
    "git_token_row",
    "repository_key",
    "secret_field",
    "usable_git_token",
]
