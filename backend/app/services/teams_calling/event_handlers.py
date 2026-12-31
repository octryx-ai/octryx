"""The calling service's side of the Teams call events: recordings to the worker, ended calls to their session."""

from __future__ import annotations

from ..teams_call_state.call_events import CallEventHandlers, CompletedRecording


def _recording_completed(recording: CompletedRecording) -> None:
    # Imported on use: the processor pulls in the speech and agent services.
    from .recording_processor import enqueue_recording

    enqueue_recording(recording)


async def _call_ended(call_id: str) -> None:
    from .call_session_state import close_call_db_session

    await close_call_db_session(call_id)


CALL_EVENT_HANDLERS = CallEventHandlers(recording_completed=_recording_completed, call_ended=_call_ended)

__all__ = ["CALL_EVENT_HANDLERS"]
