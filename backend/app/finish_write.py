"""Complete a short persistence operation before propagating caller cancellation."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Coroutine
from typing import Any

logger = logging.getLogger(__name__)


async def finish_write[T](write: Coroutine[Any, Any, T]) -> T:
    # Run ``write`` to its end, then raise a cancellation that arrived meanwhile instead of returning.
    task = asyncio.create_task(write)
    cancellation: asyncio.CancelledError | None = None
    while not task.done():
        try:
            # Waited for, never left behind: the write may use the connection of the caller's own transaction.
            await asyncio.wait({task})
        except asyncio.CancelledError as exc:
            cancellation = cancellation or exc
    if cancellation is None:
        return task.result()
    if not task.cancelled() and (failure := task.exception()) is not None:
        logger.error("database_write_failed_after_cancellation", exc_info=failure)
    raise cancellation
