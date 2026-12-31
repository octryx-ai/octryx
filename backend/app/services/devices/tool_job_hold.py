"""Does an emergency stop hold a device tool job (``tool_jobs``)? Asked before one is stored and before one is sent."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import UserDevice
from ..data_access.new_work_hold import new_work_held


async def tool_job_held(db: AsyncSession, *, workspace_id: str | None, requested_by: str | None,
                        device_ids: list[str]) -> bool:
    # A private Workspace's stop is visible only to people who see that Workspace. A job may name no requester or a
    # service account, so the owners of its devices are asked too: one who sees the stop is enough.
    owners = (await db.execute(select(UserDevice.owner_user_id).where(UserDevice.id.in_(device_ids))
                               .distinct())).scalars().all()
    for person_id in dict.fromkeys([requested_by or "", *owners]):
        if await new_work_held(db, workspace_id, person_id=person_id):
            return True
    return False


__all__ = ["tool_job_held"]
