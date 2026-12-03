"""JSON-RPC 2.0 over stdio as the Agent Client Protocol v1 frames it: one JSON object per line."""

from __future__ import annotations

import asyncio
import itertools
import json
import logging
from collections.abc import Awaitable, Callable
from typing import Any, BinaryIO

logger = logging.getLogger(__name__)

PARSE_ERROR = -32700
INVALID_REQUEST = -32600
METHOD_NOT_FOUND = -32601
INVALID_PARAMS = -32602
INTERNAL_ERROR = -32603
# A prompt may embed whole files; asyncio's 64 KiB default line limit would end the connection.
MAX_LINE_BYTES = 16 * 1024 * 1024

Handler = Callable[[str, dict[str, Any]], Awaitable[dict[str, Any] | None]]


class RpcError(Exception):
    def __init__(self, code: int, message: str, data: Any = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.data = data

    def payload(self) -> dict[str, Any]:
        error: dict[str, Any] = {"code": self.code, "message": self.message}
        if self.data is not None:
            error["data"] = self.data
        return error


class Connection:
    def __init__(self, reader: asyncio.StreamReader, out: BinaryIO, *, on_request: Handler,
                 on_notification: Handler) -> None:
        self._reader = reader
        self._out = out
        self._on_request = on_request
        self._on_notification = on_notification
        self._ids = itertools.count(1)
        self._pending: dict[int, asyncio.Future[dict[str, Any]]] = {}
        self._tasks: set[asyncio.Task[None]] = set()

    async def serve(self) -> None:
        try:
            while True:
                try:
                    line = await self._reader.readline()
                except ValueError:  # a line over MAX_LINE_BYTES: the reader drops it
                    self._parse_error()
                    continue
                if not line:
                    break
                if line.strip():
                    self._dispatch(line)
        finally:
            for future in self._pending.values():
                if not future.done():
                    future.set_exception(ConnectionError("client_disconnected"))
            for task in list(self._tasks):
                task.cancel()
            await asyncio.gather(*self._tasks, return_exceptions=True)

    async def request(self, method: str, params: dict[str, Any]) -> dict[str, Any]:
        request_id = next(self._ids)
        future: asyncio.Future[dict[str, Any]] = asyncio.get_running_loop().create_future()
        self._pending[request_id] = future
        try:
            self._write({"jsonrpc": "2.0", "id": request_id, "method": method, "params": params})
            return await future
        finally:
            self._pending.pop(request_id, None)

    def notify(self, method: str, params: dict[str, Any]) -> None:
        self._write({"jsonrpc": "2.0", "method": method, "params": params})

    def _write(self, message: dict[str, Any]) -> None:
        # Writes come from one event loop thread and are whole lines, so they never interleave.
        self._out.write(json.dumps(message, ensure_ascii=False, separators=(",", ":")).encode() + b"\n")
        self._out.flush()

    def _dispatch(self, line: bytes) -> None:
        try:
            message = json.loads(line)
        except (ValueError, RecursionError):
            self._parse_error()
            return
        if not isinstance(message, dict):
            self._write({"jsonrpc": "2.0", "id": None,
                         "error": RpcError(INVALID_REQUEST, "invalid request").payload()})
            return
        method = message.get("method")
        if method is None:
            self._resolve(message)
            return
        params = message.get("params")
        if not isinstance(method, str) or not isinstance(params, dict | None):
            if "id" in message:
                self._write({"jsonrpc": "2.0", "id": message["id"],
                             "error": RpcError(INVALID_REQUEST, "invalid request").payload()})
            return
        if "id" in message:
            self._spawn(self._answer(message["id"], method, params or {}))
        else:
            self._spawn(self._notified(method, params or {}))

    def _parse_error(self) -> None:
        self._write({"jsonrpc": "2.0", "id": None, "error": RpcError(PARSE_ERROR, "parse error").payload()})

    def _resolve(self, message: dict[str, Any]) -> None:
        future = self._pending.get(message.get("id")) if isinstance(message.get("id"), int) else None
        if future is None or future.done():
            return
        error = message.get("error")
        if isinstance(error, dict):
            code = error.get("code")
            future.set_exception(RpcError(code if isinstance(code, int) else INTERNAL_ERROR,
                                          str(error.get("message") or "")))
        else:
            result = message.get("result")
            future.set_result(result if isinstance(result, dict) else {})

    def _spawn(self, work: Awaitable[None]) -> None:
        task = asyncio.ensure_future(work)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def _answer(self, request_id: Any, method: str, params: dict[str, Any]) -> None:
        try:
            result = await self._on_request(method, params)
        except RpcError as exc:
            self._write({"jsonrpc": "2.0", "id": request_id, "error": exc.payload()})
            return
        except Exception:  # noqa: BLE001 - one failed request must not end the connection
            logger.exception("acp request %s failed", method)
            self._write({"jsonrpc": "2.0", "id": request_id,
                         "error": RpcError(INTERNAL_ERROR, "internal error").payload()})
            return
        self._write({"jsonrpc": "2.0", "id": request_id, "result": result if result is not None else {}})

    async def _notified(self, method: str, params: dict[str, Any]) -> None:
        try:
            await self._on_notification(method, params)
        except RpcError:
            pass  # a notification has nobody to answer
        except Exception:  # noqa: BLE001 - nor does a failed one
            logger.exception("acp notification %s failed", method)


__all__ = [
    "INTERNAL_ERROR",
    "PARSE_ERROR",
    "INVALID_PARAMS",
    "INVALID_REQUEST",
    "METHOD_NOT_FOUND",
    "MAX_LINE_BYTES",
    "Connection",
    "RpcError",
]
