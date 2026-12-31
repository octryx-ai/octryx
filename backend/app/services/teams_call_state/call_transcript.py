"""The session state of the running Teams calls: their binding, rolling transcript and linked chat session."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from ...time_utils import utc_now


@dataclass
class TranscriptSegment:
    start_ms: int
    end_ms: int
    speaker_label: str  # "SPEAKER_00", "SPEAKER_01", "BOT", etc.
    text: str
    speaker_name: str | None = None  # Resolved name from diarization enrollment
    speaker_source: str = ""  # "diarization", "teams_api", "bot", or ""
    timestamp: datetime = field(default_factory=utc_now)


@dataclass
class CallSessionState:
    call_id: str
    project_id: str | None
    channel_id: str | None
    started_at: datetime
    segments: list[TranscriptSegment] = field(default_factory=list)
    audio_ms_offset: int = 0  # Running audio timestamp offset
    db_session_id: str | None = None  # chat session linked to this call

    @property
    def transcript_text(self) -> str:
        if not self.segments:
            return ""
        lines = []
        for seg in self.segments:
            time_str = f"[{seg.start_ms // 60000:02d}:{(seg.start_ms % 60000) // 1000:02d}]"
            speaker = seg.speaker_name or seg.speaker_label
            lines.append(f"{time_str} {speaker}: {seg.text}")
        return "\n".join(lines)

    def add_user_segment(
        self, text: str, duration_ms: int, speaker_name: str | None = None, speaker_source: str = ""
    ) -> None:
        self.segments.append(
            TranscriptSegment(
                start_ms=self.audio_ms_offset,
                end_ms=self.audio_ms_offset + duration_ms,
                speaker_label=speaker_name or "Participant",
                text=text,
                speaker_name=speaker_name,
                speaker_source=speaker_source,
            )
        )
        self.audio_ms_offset += duration_ms

    def add_bot_segment(self, text: str) -> None:
        if self.segments:
            last_end = self.segments[-1].end_ms
        else:
            last_end = self.audio_ms_offset
        self.segments.append(
            TranscriptSegment(
                start_ms=last_end,
                end_ms=last_end,
                speaker_label="BOT",
                text=text,
            )
        )


# In-memory store for active calls
_call_states: dict[str, CallSessionState] = {}


def get_call_state(call_id: str) -> CallSessionState:
    if call_id not in _call_states:
        _call_states[call_id] = CallSessionState(
            call_id=call_id,
            project_id=None,
            channel_id=None,
            started_at=utc_now(),
        )
    return _call_states[call_id]


def find_call_state(call_id: str) -> CallSessionState | None:
    # Unlike get_call_state, a lookup never starts tracking a call.
    return _call_states.get(call_id)


def tracked_call_states() -> tuple[CallSessionState, ...]:
    return tuple(_call_states.values())


def cleanup_call_state(call_id: str) -> CallSessionState | None:
    return _call_states.pop(call_id, None)


__all__ = [
    "CallSessionState",
    "TranscriptSegment",
    "cleanup_call_state",
    "find_call_state",
    "get_call_state",
    "tracked_call_states",
]
