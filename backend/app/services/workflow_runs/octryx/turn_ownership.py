"""Which device turn drives the run's current pass: the end of another one decides nothing about it."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from ....models import DeviceJob, WorkflowRun
from .continuation_marker import _current_pass_started, _marker


async def superseded(db: AsyncSession, run: WorkflowRun, ended: DeviceJob | None) -> bool:
    # Once the original turn is over, a later turn must be able to advance the run.
    from ...devices.job_state import BUSY_STATUSES

    marker = _marker(run)
    if ended is None or not marker.get("job_id") or not _current_pass_started(run, marker):
        return False
    if marker["job_id"] == ended.id:
        return False  # one job has one turn at a time, and the device layer already matched the turn id
    current = await db.get(DeviceJob, marker["job_id"])
    if current is None or current.session_id != ended.session_id or current.status not in BUSY_STATUSES:
        return False
    return not marker.get("turn_id") or marker["turn_id"] == current.turn_id


__all__ = ["superseded"]
