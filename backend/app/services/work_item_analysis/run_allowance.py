"""The time and model attempts all steps of one governed analysis share."""

from __future__ import annotations

from ..governed_agent_run.model_call import DEFAULT_REQUEST_TIMEOUT_SECONDS
from ..governed_agent_run.refusals import failed
from ..model_dispatch.turn import MAX_MODEL_ATTEMPTS, TurnAllowance

DEADLINE_REACHED = "analysis_deadline_reached"
ATTEMPTS_EXHAUSTED = "analysis_attempts_exhausted"


def analysis_allowance(request_limit: int) -> TurnAllowance:
    # Derived from the existing limits: every permitted request keeps its full timeout and its first attempt, and
    # the retries one request may make are shared by the whole run instead of being granted to each request again.
    return TurnAllowance.lasting(request_limit * DEFAULT_REQUEST_TIMEOUT_SECONDS,
                                 max_attempts=request_limit + MAX_MODEL_ATTEMPTS - 1)


def require_open(allowance: TurnAllowance) -> None:
    if allowance.expired():
        raise failed(DEADLINE_REACHED)
    if allowance.spent():
        raise failed(ATTEMPTS_EXHAUSTED)


__all__ = ["ATTEMPTS_EXHAUSTED", "DEADLINE_REACHED", "analysis_allowance", "require_open"]
