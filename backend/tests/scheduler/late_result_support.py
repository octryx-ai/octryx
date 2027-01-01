"""The sweep another process runs once this process's lease has expired."""

from datetime import timedelta

from app.scheduler import TaskScheduler
from app.services.restart_recovery.interrupted_turns import settle_interrupted_turns
from app.services.runtime_ownership.process_lease import renew_process_lease
from app.services.runtime_ownership.settlement import TRIGGER_SWEEP


async def swept_by_another_process(claimed, *, startup=False):
    async with claimed.factory() as other:
        await renew_process_lease(other, ttl=timedelta(minutes=-1))
        await other.commit()
        if startup:
            await TaskScheduler(session_factory=claimed.factory)._mark_stale_running_runs(other)
        else:
            await settle_interrupted_turns(other, trigger=TRIGGER_SWEEP)
        await other.commit()
