"""Does an emergency stop hold new work in this Workspace right now? Read right before something is sent."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from ...models import SafeModeState
from .viewer import as_viewer

HELD_CODE = "emergency_stop"


async def new_work_held(db: AsyncSession, workspace_id: str | None, *, person_id: str) -> bool:
    with as_viewer(person_id):
        return await db.scalar(SafeModeState.blocking_query(workspace_id)) is not None


__all__ = ["HELD_CODE", "new_work_held"]
