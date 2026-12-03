from __future__ import annotations

import asyncio
import base64
import contextlib
import json
import os
import sys
import types
from pathlib import Path

import claude_agent_sdk as sdk

from octryx_claude.acp_server import AcpAgent, serve
from octryx_claude.acp_session import EditorSession
from octryx_claude.acp_updates import TurnView
from octryx_claude.device_sdk import SdkDriver
from octryx_claude.device_session import PreparedSession

SESSION_KEY = "00000000-0000-4000-8000-0000000000a1"
TOOL_USE_ID = "toolu_01"
# Only a hang ends a wait: under a loaded gate a Codex turn starts its app-server in seconds, not milliseconds.
HANG_SECONDS = 60.0


class ScriptedClaude:
    instances: list[ScriptedClaude] = []
    hold_next = False
    subagent_text = ""
    start_gate: asyncio.Event | None = None

    def __init__(self, options) -> None:
        self.options = options
        self.prompt = ""
        self.interrupted = asyncio.Event()
        self.hold = ScriptedClaude.hold_next
        ScriptedClaude.instances.append(self)

    async def __aenter__(self):
        if ScriptedClaude.start_gate is not None:
            await ScriptedClaude.start_gate.wait()
        return self

    async def __aexit__(self, *exc):
        return None

    async def query(self, prompt):
        self.prompt = prompt

    async def receive_response(self):
        yield sdk.SystemMessage(subtype="init", data={"session_id": "cs-1", "model": "claude-test"})
        yield sdk.StreamEvent(uuid="u-1", session_id="cs-1", parent_tool_use_id=None,
                              event={"type": "content_block_delta",
                                     "delta": {"type": "text_delta", "text": "Running the tests."}})
        if ScriptedClaude.subagent_text:
            yield sdk.AssistantMessage(content=[sdk.TextBlock(text=ScriptedClaude.subagent_text)], model="claude-test",
                                       parent_tool_use_id="toolu_task")
        if self.hold:
            await self.interrupted.wait()
            yield sdk.ResultMessage(subtype="error_during_execution", duration_ms=1, duration_api_ms=1,
                                    is_error=True, num_turns=1, session_id="cs-1")
            return
        tool_input = {"command": "make test"}
        yield sdk.AssistantMessage(content=[sdk.ToolUseBlock(id=TOOL_USE_ID, name="Bash", input=tool_input)],
                                   model="claude-test")
        permission = await self.options.can_use_tool(
            "Bash", tool_input, sdk.ToolPermissionContext(tool_use_id=TOOL_USE_ID))
        allowed = isinstance(permission, sdk.PermissionResultAllow)
        yield sdk.UserMessage(content=[sdk.ToolResultBlock(
            tool_use_id=TOOL_USE_ID, content="2 passed" if allowed else permission.message, is_error=not allowed)])
        yield sdk.ResultMessage(subtype="success", duration_ms=1, duration_api_ms=1, is_error=False, num_turns=1,
                                session_id="cs-1", result="Done.")

    async def interrupt(self):
        self.interrupted.set()

    async def disconnect(self):
        return None


def scripted_sdk():
    return types.SimpleNamespace(
        ClaudeAgentOptions=sdk.ClaudeAgentOptions, PermissionResultAllow=sdk.PermissionResultAllow,
        PermissionResultDeny=sdk.PermissionResultDeny, PermissionUpdate=sdk.PermissionUpdate,
        HookMatcher=sdk.HookMatcher, ClaudeSDKClient=ScriptedClaude)


class Opener:
    def __init__(self, refusal: str = "", *, announce_close: bool = False, new_driver=None, prepared=None,
                 whole_texts: bool = False) -> None:
        self.refusal = refusal
        self.whole_texts = whole_texts
        self.prepared = prepared
        self.new_driver = new_driver or (lambda: SdkDriver(sdk=scripted_sdk()))
        self.announce_close = announce_close
        self.closed = 0
        self.cwds: list[str] = []

    def __call__(self, cwd: str) -> EditorSession:
        from octryx_claude.acp_session import SessionRefusedError

        self.cwds.append(cwd)
        if self.refusal:
            raise SessionRefusedError(self.refusal)
        runtime = contextlib.ExitStack()
        runtime.callback(self._closed)
        prepared = self.prepared or PreparedSession(session_key=SESSION_KEY, cli_path="/usr/local/bin/claude",
                                   settings_path=Path("/tmp/s.json"), mcp_path=Path("/tmp/m.json"), env={},
                                   profile="governed")
        return EditorSession(session_id=SESSION_KEY, cwd=cwd, prepared=prepared, runtime=runtime,
                             new_driver=self.new_driver, view=TurnView(whole_texts=self.whole_texts))

    def _closed(self) -> None:
        self.closed += 1
        if self.announce_close:
            sys.stderr.write("runtime closed\n")
            sys.stderr.flush()


class Client:
    def __init__(self, permission_answer: dict | None = None, permission_error: dict | None = None) -> None:
        self.permission_answer = permission_answer or {"outcome": {"outcome": "selected", "optionId": "allow-once"}}
        self.permission_error = permission_error
        self.updates: list[dict] = []
        self.permission_requests: list[dict] = []
        self.unanswerable: list[dict] = []
        self._responses: dict[int, asyncio.Future] = {}
        self._next = 0

    async def start(self, agent: AcpAgent) -> None:
        self.agent = agent
        to_agent_read, self._to_agent = os.pipe()
        from_agent_read, from_agent_write = os.pipe()
        agent_in = os.fdopen(to_agent_read, "rb", buffering=0)
        agent_out = os.fdopen(from_agent_write, "wb", buffering=0)
        self._serving = asyncio.ensure_future(serve(agent, agent_in, agent_out))
        loop = asyncio.get_running_loop()
        self._reader = asyncio.StreamReader()
        await loop.connect_read_pipe(lambda: asyncio.StreamReaderProtocol(self._reader),
                                     os.fdopen(from_agent_read, "rb", buffering=0))
        self._reading = asyncio.ensure_future(self._read())

    def _send(self, message: dict) -> None:
        os.write(self._to_agent, json.dumps(message).encode() + b"\n")

    async def request(self, method: str, params: dict) -> dict:
        self._next += 1
        future = asyncio.get_running_loop().create_future()
        self._responses[self._next] = future
        self._send({"jsonrpc": "2.0", "id": self._next, "method": method, "params": params})
        return await asyncio.wait_for(future, HANG_SECONDS)

    async def raw(self, line: bytes) -> None:
        # From a thread: a frame bigger than the pipe buffer would block the loop that reads it.
        await asyncio.to_thread(_write_all, self._to_agent, line + b"\n")

    def notify(self, method: str, params: dict) -> None:
        self._send({"jsonrpc": "2.0", "method": method, "params": params})

    async def _read(self) -> None:
        while line := await self._reader.readline():
            message = json.loads(line)
            if message.get("method") == "session/update":
                self.updates.append(message["params"])
            elif message.get("method") == "session/request_permission":
                self.permission_requests.append(message["params"])
                answer = ({"error": self.permission_error} if self.permission_error
                          else {"result": self.permission_answer})
                self._send({"jsonrpc": "2.0", "id": message["id"], **answer})
            elif message.get("id") is None:
                self.unanswerable.append(message)
            else:
                self._responses.pop(message["id"]).set_result(message)

    async def stop(self) -> None:
        os.close(self._to_agent)
        await asyncio.wait_for(self._serving, HANG_SECONDS)
        self._reading.cancel()


def _write_all(fd: int, data: bytes) -> None:
    view = memoryview(data)
    while view:
        view = view[os.write(fd, view):]


def sign_in(state, user_id: str) -> None:
    from octryx_claude.tokens import GATEWAY_AUDIENCE

    claims = base64.urlsafe_b64encode(json.dumps({"sub": user_id}).encode()).decode().rstrip("=")
    state.write_credentials({"tokens": {GATEWAY_AUDIENCE: {"access_token": f"e30.{claims}.sig", "expires_at": 0}}})


def agent(opener: Opener | None = None) -> tuple[AcpAgent, Opener]:
    opener = opener or Opener()
    return AcpAgent(opener), opener
