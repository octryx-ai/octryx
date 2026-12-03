"""One live MCP client connection, held open by its own task."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import math
import os
from collections.abc import Awaitable, Callable
from contextlib import AbstractAsyncContextManager
from typing import Any

STOP_TIMEOUT_SECONDS = 10.0
TOOL_CALL_TIMEOUT_ENV = "OCTRYX_MCP_TOOL_CALL_TIMEOUT_SECONDS"
DEFAULT_TOOL_CALL_TIMEOUT_SECONDS = 300.0
log = logging.getLogger(__name__)
_REJECTED: set[str] = set()  # each bad value is logged once, not on every call


class McpCallTimeoutError(TimeoutError):
    pass


def tool_call_timeout() -> float:
    raw = os.environ.get(TOOL_CALL_TIMEOUT_ENV) or ""
    if not raw:
        return DEFAULT_TOOL_CALL_TIMEOUT_SECONDS
    try:
        configured = float(raw)
    except ValueError:
        configured = math.nan
    if math.isfinite(configured) and configured > 0:
        return configured
    if raw not in _REJECTED:
        _REJECTED.add(raw)
        log.warning("%s=%r is not a positive number of seconds; using %g", TOOL_CALL_TIMEOUT_ENV, raw,
                    DEFAULT_TOOL_CALL_TIMEOUT_SECONDS)
    return DEFAULT_TOOL_CALL_TIMEOUT_SECONDS


class McpSessionRunner:
    def __init__(
        self,
        name: str,
        open_streams: Callable[[], AbstractAsyncContextManager[Any]],
        session_factory: Callable[[Any, Any], Any],
    ) -> None:
        self.name = name
        self._open_streams = open_streams
        self._session_factory = session_factory
        self._ready = asyncio.Event()
        self._stop = asyncio.Event()
        self._task: asyncio.Task[None] | None = None
        self._error: BaseException | None = None
        self.session: Any = None

    async def start(self, timeout: float) -> Any:
        self._task = asyncio.create_task(self._run(), name=f"mcp-session:{self.name}")
        try:
            await asyncio.wait_for(self._ready.wait(), timeout=timeout)
        except TimeoutError:
            await self._cancel()
            raise
        if self._error is not None:
            await self._cancel()
            raise self._error
        return self.session

    async def _run(self) -> None:
        try:
            async with self._open_streams() as streams:
                read, write = streams[0], streams[1]
                async with self._session_factory(read, write) as session:
                    await session.initialize()
                    self.session = session
                    self._ready.set()
                    await self._stop.wait()
        except asyncio.CancelledError:
            raise
        except BaseException as exc:  # noqa: BLE001 - handed to start() or to a call; a task must not die silently
            self._error = exc
        finally:
            self.session = None
            self._ready.set()

    async def call(self, request: Awaitable[Any], timeout: float) -> Any:
        # A connection that dies under a call (a revoked token answers 401) or an answer that ends without a result
        # never answers it: the call fails instead of holding the agent's turn.
        pending = asyncio.ensure_future(request)
        try:
            waiting = {pending} if self._task is None else {pending, self._task}
            await asyncio.wait(waiting, timeout=timeout, return_when=asyncio.FIRST_COMPLETED)
            if pending.done():
                return pending.result()
        finally:
            if not pending.done():
                # Also when the caller was cancelled: the request must not outlive it. gather lets the caller's
                # own cancellation through instead of swallowing it.
                pending.cancel()
                await asyncio.gather(pending, return_exceptions=True)
        if self._task is None or not self._task.done():
            raise McpCallTimeoutError(f"MCP server '{self.name}' did not answer within {timeout:g} s")
        raise ConnectionError(f"the connection to MCP server '{self.name}' ended") from self._error

    async def stop(self) -> None:
        self._stop.set()
        task = self._task
        if task is None or task.done():
            return
        try:
            await asyncio.wait_for(asyncio.shield(task), timeout=STOP_TIMEOUT_SECONDS)
        except (TimeoutError, Exception):
            await self._cancel()

    async def _cancel(self) -> None:
        task = self._task
        if task is None or task.done():
            return
        task.cancel()
        with contextlib.suppress(BaseException):
            await task

    @property
    def running(self) -> bool:
        return self._task is not None and not self._task.done() and self.session is not None


async def bounded(runner: McpSessionRunner | None, request: Awaitable[Any], timeout: float, name: str) -> Any:
    if runner is not None:
        return await runner.call(request, timeout)
    try:
        return await asyncio.wait_for(request, timeout)
    except TimeoutError as exc:
        raise McpCallTimeoutError(f"MCP server '{name}' did not answer within {timeout:g} s") from exc


__all__ = ["DEFAULT_TOOL_CALL_TIMEOUT_SECONDS", "McpCallTimeoutError", "bounded", "McpSessionRunner", "STOP_TIMEOUT_SECONDS", "TOOL_CALL_TIMEOUT_ENV",
           "tool_call_timeout"]
