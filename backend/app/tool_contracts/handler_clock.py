"""Measures how long a tool's own handler ran, apart from the checks, approvals and records around it."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from time import monotonic
from typing import Any

Handler = Callable[..., Awaitable[Any]]


class HandlerClock:
    def __init__(self) -> None:
        self._seconds: float | None = None

    @property
    def elapsed_ms(self) -> int | None:
        # ``None``: the handler never ran, for example because the call was refused.
        return None if self._seconds is None else round(self._seconds * 1000)

    def timed(self, handler: Handler) -> Handler:
        async def run(*args: Any, **kwargs: Any) -> Any:
            started = monotonic()
            try:
                return await handler(*args, **kwargs)
            finally:
                self._seconds = (self._seconds or 0.0) + monotonic() - started

        return run


def timed_handler(context: Any, handler: Handler) -> Handler:
    clock = getattr(context, "handler_clock", None)
    return clock.timed(handler) if isinstance(clock, HandlerClock) else handler


__all__ = ["HandlerClock", "timed_handler"]
