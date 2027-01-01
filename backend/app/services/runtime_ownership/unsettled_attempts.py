"""Attempts this live process stopped executing but could not close: its lease hides them from the ordinary sweep."""

from __future__ import annotations

import asyncio
import contextvars
import logging
from collections.abc import Awaitable, Callable

logger = logging.getLogger(__name__)

AttemptKey = tuple[str, int]  # queue entry and generation

# In memory on purpose: when the process ends, its expired lease lets any other process settle the run.
_unsettled: dict[AttemptKey, tuple[Callable[[], Awaitable[object]], contextvars.Context]] = {}


def hand_over(key: AttemptKey, settle: Callable[[], Awaitable[object]]) -> None:
    _unsettled[key] = settle, contextvars.copy_context()


async def _settle(key: AttemptKey, settle: Callable[[], Awaitable[object]]) -> None:
    try:
        await settle()
    except Exception as exc:  # noqa: BLE001 - one attempt must not stop the sweep; the next sweep tries again
        logger.error("unsettled_attempt_retry_failed", extra={"entry_id": key[0], "error_type": type(exc).__name__})
        return
    _unsettled.pop(key, None)


async def settle_handed_over_attempts() -> None:
    # Together, so an unreachable database delays the lease heartbeat by one attempt's time limit, not by all of them.
    await asyncio.gather(*(
        asyncio.create_task(_settle(key, settle), context=context)
        for key, (settle, context) in list(_unsettled.items())
    ))


__all__ = ["hand_over", "settle_handed_over_attempts"]
