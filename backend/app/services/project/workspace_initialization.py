"""What every new Workspace starts with, private or shared: its rows and first settings land together or not at all."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ...db.core import ensure_savepoint_transaction
from ...models import Project, UserProject, WorkspacePolicy
from ..data_classification.workspace_level import new_workspace_default, stamp_new_workspace_default
from ..trace_capture import ensure_default_trace_capture_config

MODEL_POLICY_KEY = "model_policy"


def _all_cleared_models() -> dict[str, Any]:
    # Every admitted alias; each model's clearance and the Workspace's level still decide at use.
    return {"allowed_aliases": [], "allow_all_admitted_aliases": True, "denied_aliases": []}


async def insert_new_workspace(db: AsyncSession, project: Project, *, membership: UserProject, actor_id: str) -> None:
    # The first settings are part of the INSERT: a second write after the creation is what SQLite refuses under
    # parallel requests. A setting the caller already put into ``project.config`` wins over the default.
    default = await new_workspace_default(db)
    project.config = {MODEL_POLICY_KEY: _all_cleared_models(), **ensure_default_trace_capture_config(project.config)}
    await db.flush()
    await ensure_savepoint_transaction(db)  # else SQLite commits the Workspace with the savepoint, before the caller
    async with db.begin_nested():
        stamp_new_workspace_default(db, project, default, actor_id)
        db.add(project)
        await db.flush()
        db.add_all([membership, WorkspacePolicy(workspace_id=project.id,
                                                runtime_policy={"runtime_assignment_mode": "all_installed"})])
        await db.flush()


__all__ = ["insert_new_workspace"]
