"""A phase turn the model gateway (LiteLLM) could not serve waits until it answers and runs once more by itself; from
the pass's first such turn the wait is bounded, then the run pauses with that reason."""

from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from ....models import Session, WorkflowRun
from ....time_utils import utc_now
from ...model_gateway.inbound.refusal_note import REASON_MODEL_GATEWAY_UNAVAILABLE
from ..records import main_session_id, record_event
from .continuation_marker import FRESH_KEY, STATE_PENDING, _current_pass_started, _device_target, _marker, _set_marker
from .phase_sessions import _remember_phase_session
from .turn_failures import ATTEMPT_RETRY

GATEWAY_SINCE_KEY = "model_gateway_since"
WAIT_LIMIT_SECONDS = 30 * 60
# The device's channel looks at waiting runs every 30 s; a run waiting on the gateway is not resumed while it is down.
RETRY_SECONDS = 60
CODE_MODEL_GATEWAY_UNAVAILABLE = "model_gateway_unavailable"
EVENT_MODEL_GATEWAY_WAIT = "model_gateway_wait"


def waited_seconds(since: str) -> float:
    try:
        return (utc_now() - datetime.fromisoformat(since)).total_seconds()
    except ValueError:
        return 0.0


async def wait_for_model_gateway(db: AsyncSession, run: WorkflowRun, failure: str) -> bool:
    from ..runtime_target.device_wait import REASON_MODEL_GATEWAY, wait_for_device

    marker = _marker(run)
    if failure != REASON_MODEL_GATEWAY_UNAVAILABLE or not _current_pass_started(run, marker):
        return False
    since = str(marker.get(GATEWAY_SINCE_KEY) or utc_now().isoformat())
    waited = waited_seconds(since)
    if waited >= WAIT_LIMIT_SECONDS:
        await _pause(db, run, waited)
        return True
    await _remember_phase_session(db, run)
    # The phase resumes the session its pass started, like any retry of a temporary failure.
    _set_marker(run, {**{key: value for key, value in marker.items() if key != FRESH_KEY}, "state": STATE_PENDING,
                      "attempt": ATTEMPT_RETRY, GATEWAY_SINCE_KEY: since})
    record_event(db, run, EVENT_MODEL_GATEWAY_WAIT, node_id=run.current_node_id,
                 detail={"waited_seconds": int(waited)})
    thread_id = await main_session_id(db, run)
    thread = await db.get(Session, thread_id) if thread_id else None
    wait_for_device(db, run, node_id=str(run.current_node_id), reason=REASON_MODEL_GATEWAY,
                    thread_target=_device_target(thread),
                    retry_after=(utc_now() + timedelta(seconds=RETRY_SECONDS)).isoformat())
    return True


async def _pause(db: AsyncSession, run: WorkflowRun, waited: float) -> None:
    from ..limits import pause_run
    from ..states import PAUSE_RUNTIME_FAILED

    _set_marker(run, None)
    await pause_run(db, run, reason=PAUSE_RUNTIME_FAILED, actor_id=None, detail={
        "message": (f"The model gateway (LiteLLM) has not served this phase for {int(waited // 60)} minutes. "
                    "Run the phase again once it answers (Admin › Models shows its state), or abort the run."),
        "code": CODE_MODEL_GATEWAY_UNAVAILABLE, "resume": {"kind": "restart", "node_id": run.current_node_id}})


async def paused_after_waiting(db: AsyncSession, run: WorkflowRun) -> bool:
    # A run waiting on a LiteLLM that stays down is never resumed (``resume_for_device``): its bound is checked here.
    since = str(_marker(run).get(GATEWAY_SINCE_KEY) or "")
    waited = waited_seconds(since) if since else 0.0
    if waited < WAIT_LIMIT_SECONDS:
        return False
    run.node_state = {key: value for key, value in dict(run.node_state or {}).items() if key != "waiting"}
    await _pause(db, run, waited)
    return True


__all__ = ["CODE_MODEL_GATEWAY_UNAVAILABLE", "GATEWAY_SINCE_KEY", "WAIT_LIMIT_SECONDS", "paused_after_waiting",
           "wait_for_model_gateway"]
