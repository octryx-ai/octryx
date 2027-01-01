"""One agent step: a pass of a node on a thread, executed by exactly one executor."""

from dataclasses import dataclass
from typing import Protocol

from .runtime import Runtime, TurnHandle, TurnRefused, TurnRequest, TurnSubmitted, dispatch


@dataclass(frozen=True, slots=True, kw_only=True)
class AgentStep:
    run_id: str
    node_id: str
    entry: int
    session_id: str

    def __post_init__(self) -> None:
        if not all((self.run_id, self.node_id, self.session_id)):
            raise ValueError("an agent step needs a run, node and session")
        if type(self.entry) is not int or self.entry < 0:
            raise ValueError("invalid node entry")

    def request(self, *, prompt: str, idempotency_key: str, resume_session_id: str = "") -> TurnRequest:
        return TurnRequest(run_id=self.run_id, node_id=self.node_id, entry=self.entry, session_id=self.session_id,
                           prompt=prompt, idempotency_key=idempotency_key, resume_session_id=resume_session_id)


class StepExecutor(Runtime, Protocol):
    async def bind(self, step: AgentStep) -> TurnRefused | None:
        """Become the step's only executor. The host must void any other claim no later than the turn's commit."""
        ...


async def execute(step: AgentStep, executor: StepExecutor, *, prompt: str, idempotency_key: str,
                  resume_session_id: str = "") -> TurnHandle | TurnSubmitted | TurnRefused:
    """Make one attempt. A step that another executor holds is refused before anything is sent."""
    request = step.request(prompt=prompt, idempotency_key=idempotency_key, resume_session_id=resume_session_id)
    if (refused := await executor.bind(step)) is not None:
        return refused
    return await dispatch(executor, request)


__all__ = ["AgentStep", "StepExecutor", "execute"]
