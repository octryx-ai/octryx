"""What the Teams channel reports about a call, and the handlers the calling service binds for it."""

from __future__ import annotations

from collections.abc import Callable, Coroutine
from dataclasses import dataclass
from typing import Any, TypedDict


class CompletedRecording(TypedDict):
    call_id: str
    recording_location: str
    recording_access_token: str
    channel_id: str
    project_id: str
    https_base: str
    caller_display_name: str
    caller_id: str
    is_direct_call: bool
    completion_reason: str


@dataclass(frozen=True, slots=True)
class CallEventHandlers:
    recording_completed: Callable[[CompletedRecording], None]
    call_ended: Callable[[str], Coroutine[Any, Any, None]]


_handlers: CallEventHandlers | None = None


def bind_call_event_handlers(handlers: CallEventHandlers) -> None:
    global _handlers
    if _handlers is not None and _handlers != handlers:
        raise RuntimeError("Teams call event handlers already bound")
    _handlers = handlers


def call_event_handlers() -> CallEventHandlers:
    if _handlers is None:
        raise RuntimeError("Teams call event handlers have not been bound")
    return _handlers


__all__ = ["CallEventHandlers", "CompletedRecording", "bind_call_event_handlers", "call_event_handlers"]
