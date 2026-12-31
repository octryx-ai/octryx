"""Who executes the current pass of a run: the run's own markers name one executor, a runner turn or a server claim."""

from __future__ import annotations

import octryx_workflow

from ....models import Session, WorkflowRun
from .. import server_continuation as server
from ..octryx import continuation_marker as runner

REASON_STEP_SUPERSEDED = "step_superseded"


def current_step(run: WorkflowRun, thread: Session) -> octryx_workflow.AgentStep:
    # A run from before passes were counted has no entry: its only pass is the first one.
    return octryx_workflow.AgentStep(run_id=run.id, node_id=run.current_node_id or "",
                     entry=dict(run.node_state or {}).get("entry") or 0, session_id=thread.id)


def runner_holds_step(run: WorkflowRun) -> bool:
    return (runner.continuation_state(run) or {}).get("state") in (runner.STATE_PENDING, runner.STATE_STARTED)


def retire_server_claim(run: WorkflowRun) -> None:
    # Without its token a claim in flight commits no job (``server_dispatch``), and nothing schedules it again.
    if server._current_pass(run, server._marker(run)):
        server._set_marker(run, None)


__all__ = ["REASON_STEP_SUPERSEDED", "current_step", "retire_server_claim", "runner_holds_step"]
