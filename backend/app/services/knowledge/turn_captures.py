"""What the knowledge lobes keep of a completed chat turn: first its memories, then its episode. Each is bounded, never
fails the turn and is off unless the Workspace enables it."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from .episodes.turn_capture import run_turn_episode_capture
from .memory.auto_capture import run_turn_memory_capture


async def capture_completed_turn(*, session_factory: Callable[[], Any], session_id: str) -> None:
    await run_turn_memory_capture(session_factory=session_factory, session_id=session_id)
    await run_turn_episode_capture(session_factory=session_factory, session_id=session_id)


__all__ = ["capture_completed_turn"]
