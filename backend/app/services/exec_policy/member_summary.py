"""A Workspace's effective command policy as its member reads it."""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import Project, User
from ..tool_access_policy_config import project_enforces_read_only_tools
from ..workspace_access.bound_scope import bound_member_project_ids
from .service import get_effective_exec_policy_config


async def member_policy_summary(
    db: AsyncSession, *, user: User, bound_project_ids: list[str] | None, arguments: dict[str, Any]
) -> dict[str, Any]:
    project_id = str(arguments.get("project_id") or "").strip()
    if not project_id:
        raise HTTPException(status_code=400, detail="project_id is required")
    if project_id not in await bound_member_project_ids(db, user.id, bound_project_ids):
        raise HTTPException(status_code=403, detail="Grant is not allowed to access this project")
    config = await get_effective_exec_policy_config(db, project_id=project_id)
    project = await db.get(Project, project_id)
    project_config = dict(project.config or {}) if project is not None and isinstance(project.config, dict) else {}
    return {
        "project_id": project_id,
        "read_only_tools_enforced": project_enforces_read_only_tools(project_config),
        "always_deny_patterns": list(config.get("always_deny_patterns") or []),
        "diagnosis_read_only_commands": list(config.get("diagnosis_read_only_commands") or []),
    }


__all__ = ["member_policy_summary"]
