"""Read-only snapshots of the Teams calls in progress, for views that must never touch the live state."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from ..teams_call_state.call_audio import is_bot_speaking, temp_audio_count
from ..teams_call_state.call_transcript import CallSessionState, find_call_state, tracked_call_states

__all__ = ["LiveCall", "LiveCallSegment", "live_call", "live_calls", "recording_queue_size", "temp_audio_count"]


@dataclass(frozen=True, slots=True)
class LiveCallSegment:
    start_ms: int
    end_ms: int
    speaker_label: str
    speaker_name: str | None
    speaker_source: str
    text: str
    timestamp: datetime | None


@dataclass(frozen=True, slots=True)
class LiveCall:
    call_id: str
    project_id: str | None
    channel_id: str | None
    started_at: datetime | None
    audio_ms_offset: int
    db_session_id: str | None
    caller_display_name: str
    is_bot_speaking: bool
    transcript_text: str
    segments: tuple[LiveCallSegment, ...]


def _snapshot(state: CallSessionState) -> LiveCall:
    return LiveCall(
        call_id=state.call_id,
        project_id=state.project_id,
        channel_id=state.channel_id,
        started_at=state.started_at,
        audio_ms_offset=state.audio_ms_offset,
        db_session_id=state.db_session_id,
        caller_display_name=getattr(state, "caller_display_name", "") or "",
        is_bot_speaking=is_bot_speaking(state.call_id),
        transcript_text=state.transcript_text,
        segments=tuple(
            LiveCallSegment(
                start_ms=segment.start_ms,
                end_ms=segment.end_ms,
                speaker_label=segment.speaker_label,
                speaker_name=segment.speaker_name,
                speaker_source=segment.speaker_source,
                text=segment.text,
                timestamp=segment.timestamp,
            )
            for segment in state.segments
        ),
    )


def live_calls() -> dict[str, LiveCall]:
    return {state.call_id: _snapshot(state) for state in tracked_call_states()}


def live_call(call_id: str) -> LiveCall | None:
    state = find_call_state(call_id)
    return _snapshot(state) if state is not None else None


def recording_queue_size() -> int:
    # Imported on use: the processor pulls in the speech and agent services.
    from .recording_processor import _recording_queue

    return _recording_queue.qsize()
