"""The run states a session records for its current request, and how they are read. Writing one is the session
engine's job (``session.run_state``): starting a run also claims the turn for this process."""

from __future__ import annotations

from typing import Any

from .metadata import get_session_metadata_text

RUN_STATUS_IN_PROGRESS = "in_progress"
RUN_STATUS_AWAITING_APPROVAL = "awaiting_approval"
RUN_STATUS_AWAITING_SUBAGENTS = "awaiting_subagents"
RUN_STATUS_COMPLETED = "completed"
RUN_STATUS_FAILED = "failed"
RUN_STATUS_STOPPED = "stopped"

RUN_STATUS_METADATA_KEY = "run_status"
RUN_COMPLETION_REASON_METADATA_KEY = "run_completion_reason"


def get_session_run_status(session: Any) -> str:
    return get_session_metadata_text(session, RUN_STATUS_METADATA_KEY).lower()


def get_session_run_completion_reason(session: Any) -> str:
    return get_session_metadata_text(session, RUN_COMPLETION_REASON_METADATA_KEY).lower()


__all__ = [
    "RUN_COMPLETION_REASON_METADATA_KEY",
    "RUN_STATUS_AWAITING_APPROVAL",
    "RUN_STATUS_AWAITING_SUBAGENTS",
    "RUN_STATUS_COMPLETED",
    "RUN_STATUS_FAILED",
    "RUN_STATUS_IN_PROGRESS",
    "RUN_STATUS_METADATA_KEY",
    "RUN_STATUS_STOPPED",
    "get_session_run_completion_reason",
    "get_session_run_status",
]
