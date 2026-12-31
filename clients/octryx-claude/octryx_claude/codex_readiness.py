"""Codex MCP startup budgets and cancellable pre-turn readiness checks."""

from __future__ import annotations

import asyncio
import re
from collections.abc import Callable
from urllib.parse import urlsplit

from . import codex_trust
from .codex_appserver import AppServerClient, AppServerError
from .codex_hook_input import CODEX_MCP_SERVER

# Allow a cold header helper, the token broker and the handshake, then time to collect the verdict.
MCP_STARTUP_SECONDS = 45.0
MCP_READY_SECONDS = MCP_STARTUP_SECONDS + 5.0
_HTTP_STATUS = re.compile(r"HTTP(?:/\d+(?:\.\d+)?)?[^0-9\n]{0,40}\b([45]\d\d)\b")
_FAILED = ("authenticationRequired", "failed", "cancelled", "disabled")


async def _status(client: AppServerClient, params: dict, deadline: float, poll: float,
                  check_stop: Callable[[], None]) -> dict:
    # Poll one in-flight request so a timeout cannot repeat a thread start or a turn.
    check_stop()
    loop = asyncio.get_running_loop()
    method = "mcpServerStatus/list"
    left = deadline - loop.time()
    if left <= 0:
        raise AppServerError(method, "timeout")
    task = asyncio.create_task(client.request(method, params, timeout=left))
    try:
        while not task.done():
            left = deadline - loop.time()
            if left <= 0:
                raise AppServerError(method, "timeout")
            await asyncio.wait({task}, timeout=min(poll, left))
            check_stop()
        return task.result()
    finally:
        if not task.done():
            task.cancel()
        await asyncio.gather(task, return_exceptions=True)


async def thread_refusal(client: AppServerClient, *, thread: str, servers: set[str], origin: str,
                         check_stop: Callable[[], None], timeout: float, poll: float,
                         needed: frozenset[str] = frozenset()) -> tuple[str, str]:
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout
    reason = "not_listed"
    params = {"threadId": thread, "detail": "toolsAndAuthOnly"}
    try:
        inventory = await _status(client, params, deadline, poll, check_stop)
        if refused := codex_trust.unexpected_servers(inventory, servers):
            return "codex_repository_config_active", refused
        while loop.time() < deadline:
            listed = await _status(client, {**params, "serverName": CODEX_MCP_SERVER}, deadline, poll, check_stop)
            server = next((row for row in listed.get("data") or [] if isinstance(row, dict)
                           and row.get("name") == CODEX_MCP_SERVER), {})
            status = server.get("runtimeStatus")
            if server.get("toolsError") or status in _FAILED:
                http = _HTTP_STATUS.search(str(server.get("toolsError") or ""))
                reason = f"http_{http.group(1)}" if http else (status if status in _FAILED else "tools_error")
                break
            if status == "connected" and isinstance(server.get("tools"), dict) and server["tools"]:
                if not origin or canonical_origin(str(server.get("httpOrigin") or "")) != origin:
                    reason = "origin_changed"
                    break
                if not needed.issubset(server["tools"]):
                    reason = "missing_phase_tools"
                    break
                return "", ""
            if server:
                reason = status if status in ("notStarted", "starting", "connected") else "unknown"
            await asyncio.sleep(min(poll, max(deadline - loop.time(), 0)))
        else:
            reason = f"timeout_{reason}"
    except AppServerError as exc:
        reason = f"status_{exc.code}"
    return "codex_platform_tools_unavailable", reason


def canonical_origin(url: str) -> str:
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        return ""
    scheme, host = parts.scheme.lower(), (parts.hostname or "").lower()
    if not scheme or not host:
        return ""
    host = f"[{host}]" if ":" in host else host
    default = {"http": 80, "https": 443}.get(scheme)
    return f"{scheme}://{host}" + (f":{port}" if port is not None and port != default else "")
