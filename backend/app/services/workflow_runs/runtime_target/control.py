"""Cancel a specific workflow turn even when the runner reuses jobs."""

from octryx_workflow import TurnControl, TurnRef
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ....models import DeviceJob, WorkflowRun
from ...devices.job_state import BUSY_STATUSES
from ...devices.jobs import request_stop, thread_job
from ..octryx.continuation_marker import _marker
from ..records import main_session_id


class RunnerControl(TurnControl):
    def __init__(self, db: AsyncSession, actor_id: str):
        self.db = db
        self.actor_id = actor_id

    async def stop(self, turn: TurnRef) -> bool:
        job = await self.db.scalar(select(DeviceJob).where(
            DeviceJob.id == turn.job_id, DeviceJob.session_id == turn.session_id,
            DeviceJob.turn_id == turn.turn_id,
        ).with_for_update().execution_options(populate_existing=True))
        if job is None or job.status not in BUSY_STATUSES or job.stop_state:
            return False
        await request_stop(self.db, job, actor_id=self.actor_id)
        return True


async def stop_main_turn(db: AsyncSession, run: WorkflowRun, *, actor_id: str) -> None:
    session_id = await main_session_id(db, run)
    if not session_id:
        return
    marker = _marker(run)
    if marker.get("job_id") and marker.get("turn_id"):
        turn = TurnRef(session_id=session_id, job_id=marker["job_id"], turn_id=marker["turn_id"])
        await RunnerControl(db, actor_id).stop(turn)
        return
    # Runs created before turn tracking and queued jobs may lack a turn identifier.
    job = await thread_job(db, session_id)
    if job is None:
        return
    job = await db.scalar(select(DeviceJob).where(
        DeviceJob.id == job.id, DeviceJob.session_id == session_id,
    ).with_for_update().execution_options(populate_existing=True))
    if job is None or job.status not in BUSY_STATUSES or job.stop_state:
        return
    if marker.get("job_id") and marker["job_id"] != job.id:
        return
    if marker.get("turn_id") and marker["turn_id"] != job.turn_id:
        return
    # A queued marker without a turn ID can only refer to the first assignment.
    if marker.get("job_id") and not marker.get("turn_id") and (job.turn_count or 0) > 1:
        return
    await request_stop(db, job, actor_id=actor_id)
