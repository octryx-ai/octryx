"""A turn the platform offered is recorded with the change that offered it; the device layer tells the open chats."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession


async def offered_after_commit(db: AsyncSession, job_id: str) -> None:
    from ....models import DeviceJob
    from ...devices.turn_offers import record_turn_offer

    await record_turn_offer(db, await db.get(DeviceJob, job_id))
