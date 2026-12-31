"""Bind the workflow SDK to a claimed server turn: the session layer sends it, the claim makes it the only one."""

from __future__ import annotations

from octryx_workflow import AgentStep, TurnRefused, TurnRequest, TurnSubmitted, execute
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ....models import WorkflowRun
from ..server_dispatch import dispatch_marked
from .step import REASON_STEP_SUPERSEDED


class ServerRuntime:
    def __init__(self, db: AsyncSession, *, key: str, token: str, user_id: str, project_id: str | None,
                 runtime_target_id: str | None, session_factory):
        self.db = db
        self.key = key
        self.token = token
        self.user_id = user_id
        self.project_id = project_id
        self.runtime_target_id = runtime_target_id
        self.session_factory = session_factory

    async def bind(self, step: AgentStep) -> TurnRefused | None:
        # An early answer for a lost claim; ``dispatch_marked`` decides again in the transaction that commits the job.
        context = await self.db.scalar(select(WorkflowRun.context).where(WorkflowRun.id == step.run_id))
        await self.db.commit()  # the send reads what others committed meanwhile
        held = dict(dict(context or {}).get(self.key) or {}).get("token") == self.token
        return None if held else TurnRefused(REASON_STEP_SUPERSEDED)

    async def start(self, request: TurnRequest) -> TurnSubmitted | TurnRefused:
        from ....runtime_lifecycle import get_platform_runtime
        from ...knowledge.turn_captures import capture_completed_turn
        from ...secure_work.coding.coding_pipeline_session_sync import fail_pipeline_runs_for_session
        from ...session_contracts.turn_refusals import TurnRefusal

        with dispatch_marked(self.db, key=self.key, run_id=request.run_id, session_id=request.session_id,
                             token=self.token):
            outcome = await get_platform_runtime().sessions.messages.send_session_message(
                self.db, session_id=request.session_id, content=request.prompt, user_id=self.user_id,
                project_id=self.project_id, runtime_target_id=self.runtime_target_id,
                session_factory=self.session_factory, on_turn_unfinished=fail_pipeline_runs_for_session,
                on_turn_completed=capture_completed_turn)
        if isinstance(outcome, TurnRefusal):
            return TurnRefused(str(outcome.state))
        # The turn may have waited for a runner and is over by now: there is no turn left to address.
        return TurnSubmitted(request.session_id)


async def start_server_turn(db: AsyncSession, step: AgentStep, *, key: str, token: str, prompt: str, user_id: str,
                            project_id: str | None, runtime_target_id: str | None,
                            session_factory) -> TurnSubmitted | TurnRefused:
    executor = ServerRuntime(db, key=key, token=token, user_id=user_id, project_id=project_id,
                             runtime_target_id=runtime_target_id, session_factory=session_factory)
    return await execute(step, executor, prompt=prompt, idempotency_key=f"{key}:{step.run_id}:{step.entry}:{token}")


__all__ = ["ServerRuntime", "start_server_turn"]
