"""Recording that a session's request waits or ended. Starting a run stays with the session engine
(``session.run_state``): it also claims the turn for this process."""

from __future__ import annotations

from typing import Any

from .metadata import set_session_metadata_value
from .run_state import (
    RUN_COMPLETION_REASON_METADATA_KEY,
    RUN_STATUS_AWAITING_APPROVAL,
    RUN_STATUS_COMPLETED,
    RUN_STATUS_METADATA_KEY,
    RUN_STATUS_STOPPED,
)

_NOT_RUNNING = frozenset({RUN_STATUS_AWAITING_APPROVAL, RUN_STATUS_COMPLETED, RUN_STATUS_STOPPED})


def record_run_not_running(session: Any, run_status: str, reason: str) -> None:
    if run_status not in _NOT_RUNNING:
        raise ValueError(f"run status {run_status!r} is recorded by the session engine")
    set_session_metadata_value(session, RUN_STATUS_METADATA_KEY, run_status)
    set_session_metadata_value(session, RUN_COMPLETION_REASON_METADATA_KEY, reason)


__all__ = ["record_run_not_running"]
