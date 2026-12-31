"""The runtimes a Workspace's settings select for a platform model call, before dispatch admission."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from .assignment_policy import runtime_assignment_mode, selected_runtime_target_ids
from .execution_view import get_workspace_default_runtime_target_id, get_workspace_execution_view

RuntimeResolver = Callable[..., Awaitable[list[dict[str, Any]]]]


async def configured_runtimes(db: AsyncSession, project_id: str | None, *,
                              resolve: RuntimeResolver) -> list[dict[str, Any]]:
    # ``resolve`` is the control plane's resolver: the caller names it, the Workspace settings only bound its answer.
    view = (
        await get_workspace_execution_view(db, workspace_id=project_id, ensure_foundation=False)
        if project_id
        else None
    )
    default_target_id = get_workspace_default_runtime_target_id(view) or None
    runtimes = await resolve(db, runtime_target_id=default_target_id)
    if runtime_assignment_mode(view) == "selected_only":
        allowed = selected_runtime_target_ids(view)
        runtimes = [runtime for runtime in runtimes if str(runtime.get("target_id") or "") in allowed]
    return runtimes


__all__ = ["RuntimeResolver", "configured_runtimes"]
