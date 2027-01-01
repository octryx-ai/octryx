"""Turns of devices that left without a goodbye: found periodically, whether or not a channel or a route looks."""

from __future__ import annotations

import logging

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import DeviceJob, DeviceJobApproval, UserDevice
from ...time_utils import utc_now
from .hub import device_hub
from .job_approvals import expire_due_approvals
from .job_notices import JobNotices
from .job_state import ACTIVE_STATUSES, STATUS_LOST, serialize_approval
from .jobs import mark_lost_jobs

logger = logging.getLogger(__name__)


async def _devices_to_check(db: AsyncSession) -> list[str]:
    active = select(DeviceJob.device_id).where(DeviceJob.status.in_(ACTIVE_STATUSES), DeviceJob.device_id.is_not(None))
    overdue = select(DeviceJob.device_id).join(DeviceJobApproval, DeviceJobApproval.job_id == DeviceJob.id).where(
        DeviceJob.device_id.is_not(None), DeviceJobApproval.status == "pending",
        DeviceJobApproval.expires_at <= utc_now())
    return sorted((await db.execute(active.union(overdue))).scalars().all())


async def _start_grace(db: AsyncSession, device_id: str) -> None:
    # Counted from now, not from the last sign of life: after a platform outage every device needs time to return.
    jobs = (await db.execute(select(DeviceJob).where(
        DeviceJob.device_id == device_id, DeviceJob.status.in_(ACTIVE_STATUSES), DeviceJob.disconnected_at.is_(None))
        .order_by(DeviceJob.id).with_for_update().execution_options(populate_existing=True))).scalars().all()
    for job in jobs:
        job.disconnected_at = utc_now()
    await db.flush()


async def _sweep_device(db: AsyncSession, device_id: str) -> int:
    # The channel's lock order, device before jobs: a reconnect or an event waits for this decision, or it for them.
    device = await db.get(UserDevice, device_id, with_for_update={"key_share": True}, populate_existing=True)
    if device is None or device_hub.reachable(device):
        return 0  # a connected device's channel does this itself
    notices = JobNotices(db)
    for approval in await expire_due_approvals(db, device_id=device_id):
        job = await db.get(DeviceJob, approval.job_id)
        notices.add(job, {"eventType": "approval_expired", "approval": serialize_approval(approval)})
    await _start_grace(db, device_id)
    lost = await mark_lost_jobs(db, device_id=device_id)
    for job in lost:
        notices.add(job, {"eventType": STATUS_LOST})
    return len(lost)


async def sweep_silent_devices(db: AsyncSession) -> int:
    lost = 0
    for device_id in await _devices_to_check(db):
        try:
            ended = await _sweep_device(db, device_id)
            await db.commit()  # one device at a time: no lock is held while the next one is looked at
            lost += ended
        except Exception:  # noqa: BLE001 - one device's failure never holds back the others; the next sweep retries
            await db.rollback()
            logger.exception("device_job_sweep.failed device=%s", device_id)
    return lost


__all__ = ["sweep_silent_devices"]
