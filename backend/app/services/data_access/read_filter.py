"""What a service asks of the read filter (``db/read_filter``, which every session has from its first statement): the
Workspaces hidden from the current viewer, and the check before a lazy create in one."""

from __future__ import annotations

from ...data_viewer import PlatformMaintenance, ViewerNotSetError, current_viewer
from ...db.read_filter import (
    PRIVATE_ACCESS_MODE,
    UnfilteredReadError,
    forget_maintenance_rows,
    hidden_workspace_ids,
    install,
)


async def hidden_from_viewer(db) -> tuple[str, ...]:
    viewer = current_viewer()
    if viewer is None:
        raise ViewerNotSetError(["projects"])
    if isinstance(viewer, PlatformMaintenance):
        return ()
    return await db.run_sync(lambda session: hidden_workspace_ids(session, viewer.user_id, viewer.workspace_id))


class HiddenWorkspaceError(RuntimeError):
    def __init__(self, workspace_id: str) -> None:
        super().__init__(f"Workspace {workspace_id} is hidden from the current viewer; nothing may be created in it "
                         "on its behalf (rows it cannot see would collide)")
        self.workspace_id = workspace_id


async def require_visible_workspace(db, workspace_id: str) -> None:
    # Before a lazy create: rows the viewer cannot see would be duplicated or overwritten.
    if workspace_id in await hidden_from_viewer(db):
        raise HiddenWorkspaceError(workspace_id)


__all__ = [
    "PRIVATE_ACCESS_MODE", "HiddenWorkspaceError", "UnfilteredReadError", "forget_maintenance_rows",
    "hidden_from_viewer", "hidden_workspace_ids", "install", "require_visible_workspace",
]
