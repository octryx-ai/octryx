"""Connection ownership across API replicas: the newest connection of a device owns its turns and events."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import UserDevice
from ...time_utils import utc_now
from ..data_access import as_viewer
from ..runner_access.runner_tenant import runner_channel_viewer
from .registry import report_device_state


def _advance(device: UserDevice, previous: datetime | None) -> datetime:
    if previous is not None and device.last_seen_at <= previous:
        device.last_seen_at = previous + timedelta(microseconds=1)
    return device.last_seen_at


class ChannelLease:
    # ``last_seen_at`` is the owner's stamp: every handshake and renewal advances it under the device's row lock.

    def __init__(self) -> None:
        self.device_id = ""
        self._stamp: datetime | None = None
        # Set before a renewal commits: this connection's other transaction may read the new stamp first.
        self._renewing: datetime | None = None

    def take(self, device: UserDevice, previous: datetime | None) -> None:
        self.device_id, self._stamp = device.id, _advance(device, previous)

    def _mine(self, seen: datetime | None) -> bool:
        return seen is not None and seen in (self._stamp, self._renewing)

    async def _locked(self, db: AsyncSession) -> UserDevice | None:
        # NO KEY UPDATE: replicas exclude each other, while new jobs may still reference the device.
        return await db.get(UserDevice, self.device_id, with_for_update={"key_share": True}, populate_existing=True)

    async def hold(self, db: AsyncSession) -> UserDevice | None:
        # Take it before any job row, as the handshake does. Kept until the transaction ends.
        device = await self._locked(db)
        return device if device is not None and self._mine(device.last_seen_at) else None

    async def owned(self, db: AsyncSession) -> bool:
        # Without a lock, for work whose own commit may have ended ``hold``.
        return self._mine(await db.scalar(select(UserDevice.last_seen_at).where(UserDevice.id == self.device_id)))

    async def commit(self, db: AsyncSession) -> bool:
        if await self.owned(db):
            await db.commit()
            return True
        await db.rollback()
        return False

    async def renew(self, db: AsyncSession, state: dict | None) -> bool:
        device = await self.hold(db)
        if device is None:
            return False
        previous = device.last_seen_at
        if state is not None:
            await report_device_state(db, device, state)
        else:
            device.last_seen_at = utc_now()
        self._renewing = _advance(device, previous)
        await db.commit()
        self._stamp = self._renewing
        return True

    async def release(self, db: AsyncSession, *, runner: bool) -> bool:
        # True: the caller may mark the device's jobs disconnected in this transaction.
        device = await self.hold(db)
        if device is None or not runner:
            return device is not None  # a person's device keeps the time it was last seen
        # Stop routing to a runner before job cleanup, which can independently fail.
        device.last_seen_at = None
        await db.commit()
        device = await self._locked(db)
        return device is not None and device.last_seen_at is None  # else it connected again in between


@asynccontextmanager
async def turn_viewer(runner: bool, db: AsyncSession, device_id: str) -> AsyncIterator[None]:
    # The runner service account has no memberships. Read turns as the current tenant.
    owner = await runner_channel_viewer(db, device_id) if runner else None
    if owner is None:
        yield
        return
    with as_viewer(owner):
        yield
