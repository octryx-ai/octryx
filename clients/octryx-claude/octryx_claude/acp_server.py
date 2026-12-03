"""``octryx acp``: the Agent Client Protocol (v1) agent an editor starts. Each editor session is a governed
Octryx session whose turns run through the device turn driver; the platform's hooks decide every tool call first."""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import functools
import os
import signal
import sys
import uuid
from collections.abc import Callable
from typing import Any, BinaryIO

from . import __version__, engine_choice
from .acp_load import SessionKeeping
from .acp_session import EditorSession, SessionRefusedError, open_codex_session, open_session
from .acp_store import AcpStore, history_prompt, signed_in_user
from .acp_updates import (
    CANCELLED,
    REJECTED,
    agent_text,
    mcp_notice,
    permission_request,
    prompt_text,
    updates_for,
    verdict,
)
from .acp_wire import (
    INVALID_PARAMS,
    MAX_LINE_BYTES,
    METHOD_NOT_FOUND,
    Connection,
    RpcError,
)
from .device_sdk import DriverStartError, DriverUnavailableError
from .device_sdk_events import input_preview
from .state import LocalState

PROTOCOL_VERSION = 1
# Implementation-defined server errors (JSON-RPC reserves -32000..-32099; ACP itself uses -32000 and -32002).
SESSION_NOT_STARTED = -32050
TURN_FAILED = -32051

Opener = Callable[[str], EditorSession]


class AcpAgent(SessionKeeping):
    def __init__(self, opener: Opener, *, title: str = "Octryx (Claude Code)",
                 engine: str = engine_choice.CLAUDE_CODE, store: AcpStore | None = None) -> None:
        self.connection: Connection | None = None
        self._opener = opener
        self._title = title
        self._engine = engine
        self._store = store
        self._loading: set[str] = set()
        self._unkept: set[str] = set()
        self._sessions: dict[str, EditorSession] = {}
        self._open_lock = asyncio.Lock()

    async def on_request(self, method: str, params: dict[str, Any]) -> dict[str, Any]:
        if method == "initialize":
            return self._initialize()
        if method == "authenticate":
            raise RpcError(INVALID_PARAMS, "no authentication method: sign in with `octryx login` in a terminal")
        if method == "session/new":
            return await self._new_session(params)
        if method == "session/prompt":
            return await self._prompt(params)
        if method == "session/load" and self._store is not None:
            return await self._load_session(params)
        raise RpcError(METHOD_NOT_FOUND, f"method not found: {method}")

    async def on_notification(self, method: str, params: dict[str, Any]) -> None:
        if method == "session/cancel":
            await self._cancel(params)

    async def close(self) -> None:
        sessions, self._sessions = list(self._sessions.values()), {}
        with contextlib.ExitStack() as closing:
            for session in sessions:
                closing.callback(session.close)
            for session in sessions:
                if session.driver is not None:
                    # One engine that fails to stop must not keep the other sessions' runtimes open.
                    with contextlib.suppress(Exception):
                        await session.driver.disconnect()

    def _initialize(self) -> dict[str, Any]:
        # The client's version is not echoed: v1 is the only one served, the client disconnects when it lacks it.
        return {
            "protocolVersion": PROTOCOL_VERSION,
            "agentCapabilities": {
                "loadSession": self._store is not None,
                "promptCapabilities": {"image": False, "audio": False, "embeddedContext": True},
                "mcpCapabilities": {"http": False, "sse": False},
            },
            "agentInfo": {"name": "octryx", "title": self._title, "version": __version__},
            "authMethods": [],
        }

    async def _open(self, params: dict[str, Any]) -> EditorSession:
        cwd = params.get("cwd")
        if not isinstance(cwd, str) or not os.path.isabs(cwd) or not os.path.isdir(cwd):
            raise RpcError(INVALID_PARAMS, "cwd must be an existing absolute folder")
        servers = params.get("mcpServers") or []
        if not isinstance(servers, list):
            raise RpcError(INVALID_PARAMS, "mcpServers must be a list")
        # Only the names: an editor's server env and headers are never echoed.
        refused = [str(server.get("name") or "unnamed") for server in servers if isinstance(server, dict)]
        async with self._open_lock:
            try:
                session = await asyncio.to_thread(self._opener, cwd)
            except SessionRefusedError as exc:
                raise RpcError(SESSION_NOT_STARTED, str(exc)) from exc
        if refused:
            session.notices.append(mcp_notice(refused))
        return session

    async def _new_session(self, params: dict[str, Any]) -> dict[str, Any]:
        session = await self._open(params)
        session.user_id = signed_in_user(self._store.state) if self._store is not None else ""
        if not self._hold(session):  # a fresh session key: only a clash of ids could find it held
            session.close()
            raise RpcError(SESSION_NOT_STARTED, "session id already held by another editor process")
        self._sessions[session.session_id] = session
        self._remember(session)
        return {"sessionId": session.session_id}

    def _session(self, params: dict[str, Any]) -> EditorSession:
        session = self._sessions.get(str(params.get("sessionId") or ""))
        if session is None:
            raise RpcError(INVALID_PARAMS, "unknown sessionId")
        return session

    async def _prompt(self, params: dict[str, Any]) -> dict[str, Any]:
        session = self._session(params)
        text = prompt_text(params.get("prompt"))
        if session.prompting:
            raise RpcError(INVALID_PARAMS, "a prompt is already running in this session")
        session.history.user(history_prompt(params["prompt"]))
        session.prompting, session.cancelled = True, False
        notices, session.notices = session.notices, []
        for notice in notices:
            self._update(session, agent_text(notice))
            session.history.end_text()
        session.driver = session.new_driver()  # a driver that was interrupted stays stopped
        session.view.streamed = False
        try:
            result = await session.driver.run_turn(
                session.prepared, cwd=session.cwd, prompt=text, resume=session.claude_session_id,
                decide=functools.partial(self._decide, session), emit=functools.partial(self._emit, session))
        except (DriverStartError, DriverUnavailableError) as exc:
            raise RpcError(TURN_FAILED, f"turn not started: {exc.code}") from exc
        finally:
            session.prompting = False
        session.claude_session_id = result.get("claude_session_id") or session.claude_session_id
        session.history.end_text()
        self._remember(session)
        if session.after_turn is not None and (notice := session.after_turn(result)):
            self._update(session, agent_text(notice))
        if session.cancelled:
            return {"stopReason": "cancelled"}
        if result.get("status") == "success":
            return {"stopReason": "end_turn"}
        raise RpcError(TURN_FAILED, f"turn failed: {result.get('error') or result.get('status') or 'error'}")

    async def _cancel(self, params: dict[str, Any]) -> None:
        session = self._session(params)
        if session.prompting and session.driver is not None:
            session.cancelled = True
            await session.driver.interrupt()

    async def _emit(self, session: EditorSession, event: dict[str, Any]) -> None:
        session.history.event(event)
        for update in updates_for(event, session.view):
            self._update(session, update)

    async def _decide(self, session: EditorSession, tool: str, tool_input: dict[str, Any],
                      tool_use_id: str = "") -> tuple[str, str]:
        if session.cancelled or self.connection is None:
            return "deny", CANCELLED
        call_id = tool_use_id or f"permission-{uuid.uuid4()}"
        session.view.tool_calls.add(call_id)
        request = permission_request(session.session_id, tool, tool_input, call_id, input_preview(tool, tool_input))
        try:
            answer = await self.connection.request("session/request_permission", request)
        except (RpcError, ConnectionError):
            return "deny", REJECTED
        return verdict(answer)

    def _update(self, session: EditorSession, update: dict[str, Any]) -> None:
        if update.get("sessionUpdate") == "agent_message_chunk":
            session.history.agent(str(update["content"]["text"]))
        self._send(session, update)

    def _send(self, session: EditorSession, update: dict[str, Any]) -> None:
        if self.connection is not None:
            self.connection.notify("session/update", {"sessionId": session.session_id, "update": update})


def _flag_refusal(args: argparse.Namespace) -> str:
    codex = args.engine == engine_choice.CODEX
    if args.model and not codex:
        return "--model applies to --engine codex only"
    if args.no_code_intelligence and codex:
        return "--no-code-intelligence applies to --engine claude_code only"
    return ""


async def serve(agent: AcpAgent, protocol_in: BinaryIO, protocol_out: BinaryIO) -> None:
    loop = asyncio.get_running_loop()
    reader = asyncio.StreamReader(limit=MAX_LINE_BYTES)
    await loop.connect_read_pipe(lambda: asyncio.StreamReaderProtocol(reader), protocol_in)
    agent.connection = Connection(reader, protocol_out, on_request=agent.on_request,
                                  on_notification=agent.on_notification)
    # An editor that stops the agent with SIGTERM or SIGHUP still gets the sessions' runtimes closed.
    stopped = asyncio.Event()
    signals = (signal.SIGTERM, signal.SIGHUP)
    for signum in signals:
        loop.add_signal_handler(signum, stopped.set)
    serving = asyncio.ensure_future(agent.connection.serve())
    stopping = asyncio.ensure_future(stopped.wait())
    try:
        await asyncio.wait({serving, stopping}, return_when=asyncio.FIRST_COMPLETED)
    finally:
        for signum in signals:
            loop.remove_signal_handler(signum)
        for task in (serving, stopping):
            task.cancel()
        await asyncio.gather(serving, stopping, return_exceptions=True)
        await agent.close()
    if not serving.cancelled() and (failure := serving.exception()) is not None:
        raise failure


def run(args: argparse.Namespace, state: LocalState) -> int:
    if refused := _flag_refusal(args):
        sys.stderr.write(f"octryx-claude: denied: {refused}\n")
        return 2
    # stdout carries the protocol only: whatever the launcher or a child prints goes to stderr, and nothing
    # may read the editor's stdin (a prompt for a seat login would eat protocol lines).
    protocol_out = os.fdopen(os.dup(sys.stdout.fileno()), "wb")
    protocol_in = os.fdopen(os.dup(sys.stdin.fileno()), "rb", buffering=0)
    os.dup2(sys.stderr.fileno(), sys.stdout.fileno())
    null = os.open(os.devnull, os.O_RDONLY)
    os.dup2(null, sys.stdin.fileno())
    os.close(null)
    if args.engine == engine_choice.CODEX:
        agent = AcpAgent(functools.partial(open_codex_session, args, state), title="Octryx (Codex)",
                         engine=engine_choice.CODEX, store=AcpStore(state))
    else:
        agent = AcpAgent(functools.partial(open_session, args, state), store=AcpStore(state))
    try:
        asyncio.run(serve(agent, protocol_in, protocol_out))
    except KeyboardInterrupt:
        return 130
    return 0


__all__ = [
    "PROTOCOL_VERSION",
    "SESSION_NOT_STARTED",
    "TURN_FAILED",
    "AcpAgent",
    "run",
    "serve",
]
