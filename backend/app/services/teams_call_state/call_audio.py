"""Audio of the running Teams calls: prompts Graph fetches by URL, and whether the bot is speaking."""

from __future__ import annotations

import asyncio
import uuid

# file id -> audio bytes, served by the temp audio route.
_temp_audio: dict[str, bytes] = {}

# call id -> event set once the bot finished speaking; while an entry exists, no recording is restarted.
_playback_locks: dict[str, asyncio.Event] = {}


def publish_temp_audio(https_base: str, call_id: str, audio: bytes) -> str:
    # The URL Graph fetches the prompt from (the temp audio route serves it).
    file_id = str(uuid.uuid4())
    _temp_audio[file_id] = audio
    return f"{https_base}/api/v1/teams/calls/{call_id}/audio/temp/{file_id}"


def get_temp_audio(file_id: str) -> bytes | None:
    return _temp_audio.get(file_id)


def temp_audio_count() -> int:
    return len(_temp_audio)


def begin_playback(call_id: str) -> None:
    # Always a fresh event: an earlier prompt of the same call may have set the previous one.
    _playback_locks[call_id] = asyncio.Event()


def is_bot_speaking(call_id: str) -> bool:
    return call_id in _playback_locks


def playback_event(call_id: str) -> asyncio.Event | None:
    return _playback_locks.get(call_id)


def signal_playback_done(call_id: str) -> None:
    evt = _playback_locks.get(call_id)
    if evt and not evt.is_set():
        evt.set()


def end_playback(call_id: str) -> None:
    _playback_locks.pop(call_id, None)


__all__ = [
    "begin_playback",
    "end_playback",
    "get_temp_audio",
    "is_bot_speaking",
    "playback_event",
    "publish_temp_audio",
    "signal_playback_done",
    "temp_audio_count",
]
