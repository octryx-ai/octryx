"""Bind the workflow SDK to an authorized thread on a device or a managed runner."""

from __future__ import annotations

from typing import Any

from octryx_workflow import AgentStep, Location, TurnHandle, TurnRefused, TurnRequest, TurnSubmitted, execute
from sqlalchemy.ext.asyncio import AsyncSession

from ....models import DeviceJob, Session, UserDevice, WorkflowRun
from ...agent_gateway.engine_keys import ENGINES
from ...devices.runner_pool import POOL_DEVICE_ID, is_pool_runner
from .step import current_step, retire_server_claim


class RunnerRuntime:
    def __init__(self, db: AsyncSession, run: WorkflowRun, thread: Session, target: dict[str, Any], *,
                 message_on_accept: bool):
        self.db = db
        self.run = run
        self.thread = thread
        self.target = target
        self.message_on_accept = message_on_accept

    async def bind(self, step: AgentStep) -> TurnRefused | None:
        # The session's job admits one turn at a time; a server claim has no job yet, so it ends here.
        retire_server_claim(self.run)
        return None

    async def start(self, request: TurnRequest) -> TurnHandle | TurnRefused:
        from ...devices.chat_turn import DeviceTurnStarted, start_device_turn

        if request.session_id != self.thread.id:
            return TurnRefused("session_not_found")
        started = await start_device_turn(
            self.db, user_id=self.thread.user_id, prompt=request.prompt, target=self.target,
            session_id=request.session_id, fresh_session=not request.resume_session_id,
            resume_session_id=request.resume_session_id, idempotency_key=request.idempotency_key,
            message_on_accept=self.message_on_accept)
        if not isinstance(started, DeviceTurnStarted):
            return TurnRefused(started.reason)
        # Engine selection happens inside the device policy and may be pinned by a resumed session.
        job = await self.db.get(DeviceJob, started.job_id)
        expected = self.target.get("device_id")
        if (job is None or job.workspace_id != self.thread.project_id or job.engine not in ENGINES
                or job.owner_user_id != self.thread.user_id or not job.device_id
                or expected not in (None, POOL_DEVICE_ID, job.device_id)):
            raise ValueError("runtime returned an unbound workflow job")
        device = await self.db.get(UserDevice, job.device_id)
        if device is None:
            raise ValueError("runtime returned a missing runner")
        location = Location.SERVER if await is_pool_runner(self.db, device) else Location.DEVICE
        if expected == POOL_DEVICE_ID and location != Location.SERVER:
            raise ValueError("runtime returned a non-pool runner")
        return TurnHandle(session_id=job.session_id, job_id=job.id, turn_id=job.turn_id,
                          engine=job.engine, location=location)


async def start_turn(db: AsyncSession, run: WorkflowRun, thread: Session, *, target: dict[str, Any],
                     prompt: str, idempotency_key: str, resume_session_id: str = "",
                     message_on_accept: bool = False) -> TurnHandle | TurnRefused:
    runtime = RunnerRuntime(db, run, thread, target, message_on_accept=message_on_accept)
    started = await execute(current_step(run, thread), runtime, prompt=prompt, idempotency_key=idempotency_key,
                            resume_session_id=resume_session_id)
    if isinstance(started, TurnSubmitted):
        raise ValueError("a runner turn needs an addressable handle")
    return started
