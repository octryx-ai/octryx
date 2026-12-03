"""Which of the Workspace's Actions an integration may invoke: an explicit grant on the Action, set by a Workspace
admin. A granted Action runs as the integration's principal (its cap, its audit), never as the Action's owner."""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import Task, User, WorkspaceIntegration
from .service import _audit, _authorize, _integration

GRANTS_KEY = "invocation_grants"
ACTION_NOT_FOUND = {"code": "action_not_found", "message": "The Workspace has no such Action."}


def action_grants(task: Task) -> list[str]:
    grants = dict(task.config or {}).get(GRANTS_KEY) if isinstance(task.config, dict) else None
    return [str(item) for item in grants] if isinstance(grants, list) else []


async def integration_of_principal(db: AsyncSession, user_id: str) -> WorkspaceIntegration | None:
    return (await db.execute(select(WorkspaceIntegration).where(
        WorkspaceIntegration.principal_user_id == user_id,
        WorkspaceIntegration.deleted_at.is_(None)))).scalar_one_or_none()


async def granted_actions(db: AsyncSession, integration: WorkspaceIntegration) -> list[str]:
    tasks = (await db.execute(select(Task).where(Task.project_id == integration.project_id))).scalars()
    return sorted(task.id for task in tasks if integration.id in action_grants(task))


async def set_action_grant(db: AsyncSession, user: User, workspace_id: str, integration_id: str, task_id: str, *,
                           granted: bool) -> dict[str, Any]:
    workspace_id = await _authorize(db, user, workspace_id)
    integration = await _integration(db, workspace_id, integration_id)
    task = await db.get(Task, task_id)
    if task is None or task.project_id != workspace_id:
        raise HTTPException(status_code=404, detail=ACTION_NOT_FOUND)
    others = [item for item in action_grants(task) if item != integration.id]
    task.config = {**dict(task.config or {}), GRANTS_KEY: [*others, integration.id] if granted else others}
    db.add(_audit(user, integration, "action_granted" if granted else "action_revoked", task_id=task.id,
                  task_name=task.name))
    await db.commit()
    return {"integration_id": integration.id, "action_id": task.id, "granted": granted}


__all__ = ["GRANTS_KEY", "action_grants", "granted_actions", "integration_of_principal", "set_action_grant"]
