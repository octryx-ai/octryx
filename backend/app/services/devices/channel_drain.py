"""Ending a device channel's loops without cutting a database transaction in half."""

from __future__ import annotations

import asyncio
import contextlib

from .channel_protocol import DeviceChannelConnection

# A round is normally milliseconds; one that outlasts this (a hung socket or database) is cancelled.
STOP_GRACE_SECONDS = 5.0


async def closed_within(connection: DeviceChannelConnection, seconds: float) -> bool:
    with contextlib.suppress(TimeoutError):
        await asyncio.wait_for(connection.closed.wait(), seconds)
    return connection.closed.is_set()


async def stop_loops(connection: DeviceChannelConnection, *loops: asyncio.Task) -> None:
    # Cancelling a running statement drops its database connection, and on SQLite can leave the write lock behind,
    # which blocks the disconnect's own writes. Both loops end at ``closed`` once their current round is done.
    connection.closed.set()
    try:
        await asyncio.wait(loops, timeout=STOP_GRACE_SECONDS)
    finally:
        for task in loops:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await task
