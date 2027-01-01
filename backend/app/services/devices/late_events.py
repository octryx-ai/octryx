"""Device events that arrive after their turn ended, or that name an earlier turn of the job (``job_events``)."""

from __future__ import annotations

from typing import Any

from ...models import DeviceJob
from .job_state import STATUS_CLOSED, STATUS_FAILED, STATUS_LOST, STATUS_REJECTED

ENDED_STATUSES = frozenset({STATUS_CLOSED, STATUS_FAILED, STATUS_LOST, STATUS_REJECTED})
ENDED_TURN_STATES = frozenset({"cancelled", "done", "failed", "rejected"})
TURN_ANSWERS = frozenset({"job_failed", "job_rejected", "turn_finished"})
TURN_EVENTS = TURN_ANSWERS | {"approval_request", "job_accepted"}


def outdated(job: DeviceJob, message_type: str, body: dict[str, Any]) -> bool:
    # Work reports (a pushed branch, token counts) stay true after the turn; its state and session do not.
    if message_type not in TURN_EVENTS and not (message_type == "job_event" and body.get("kind") == "session"):
        return False
    turn_id = str(body.get("turn_id") or "")
    if turn_id and turn_id != (job.turn_id or ""):
        return True
    return job.status in ENDED_STATUSES or job.turn_state in ENDED_TURN_STATES


def settle_stop(job: DeviceJob, message_type: str, body: dict[str, Any]) -> None:
    if str(body.get("turn_id") or "") != (job.turn_id or ""):
        return
    if message_type in TURN_ANSWERS:
        job.stop_state = None  # it no longer runs there
    elif message_type == "job_accepted" and job.turn_state != "done":
        job.stop_state = "pending"  # the device only now started a turn that is already over here


__all__ = ["outdated", "settle_stop"]
