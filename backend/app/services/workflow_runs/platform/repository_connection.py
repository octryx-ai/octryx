"""The connection that serves a run's repository, for every repository provider."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ....models import WorkflowRun
from ...named_connections.service_config import planned_tool_config
from ...project.service import get_project_config

# The connection signs in as the requester, so they are the pull request's author and cannot review it.
REQUESTER_IS_AUTHOR = "requester_is_author"


async def serving_config(db: AsyncSession, run: WorkflowRun, repo_args: dict[str, Any], *,
                         tool_name: str) -> dict[str, Any]:
    base = await get_project_config(run.project_id, db) if run.project_id else {}
    return planned_tool_config(tool_name, repo_args, base, agent_tool=False)


__all__ = ["REQUESTER_IS_AUTHOR", "serving_config"]
