"""One turn or compaction on an open Codex thread: its events, its approval requests and its interruption."""

from __future__ import annotations

import asyncio
from typing import Any

from . import local_decision_rules
from .codex_appserver import EXITED, AppServerClient, AppServerError, UnknownServerRequestError
from .codex_errors import ERROR_OTHER, error_kind
from .codex_events import context_of, limit_code, map_hook, map_item, usage_of

TURN_TIMEOUT = 6 * 60 * 60.0
INTERRUPT_TIMEOUT = 10.0
_ANSWER_PHASES = (None, "final_answer")
_TURN_STATES = ("completed", "interrupted", "failed")


class CodexStoppedError(Exception):
    pass


class CodexTurns:
    def __init__(self) -> None:
        self._client: AppServerClient | None = None
        self._decide: Any = None
        self._read_only = self._restricted = self._stopped = False
        self._thread = self._turn = self._state_root = ""

    def _check_stop(self) -> None:
        if self._stopped:
            raise CodexStoppedError

    async def _compact(self, *, emit: Any, result: dict[str, Any], usage: dict[str, int]) -> bool:
        client = self._client
        if client is None:
            raise CodexStoppedError
        await client.request("thread/compact/start", {"threadId": self._thread})
        while True:
            message = await asyncio.wait_for(client.next_notification(), TURN_TIMEOUT)
            method, params = message.get("method"), message.get("params") or {}
            if method == EXITED:
                result["error"] = "codex_app_server_exited"
                return False
            if params.get("threadId") not in (None, self._thread):
                continue
            if method == "thread/tokenUsage/updated":
                token_usage = params.get("tokenUsage") or {}
                for key, value in usage_of(token_usage.get("last")).items():
                    usage[key] = usage.get(key, 0) + value
                if (context := context_of(token_usage)) is not None:
                    await emit(context)
            elif method == "turn/completed":
                status = str((params.get("turn") or {}).get("status") or "")
                if status != "completed":
                    result["error"] = f"codex_compact_{status or 'failed'}"
                return status == "completed"

    async def _turn_once(self, prompt: str, *, emit: Any, result: dict[str, Any], usage: dict[str, int]) -> bool:
        client = self._client
        if client is None:
            raise CodexStoppedError
        self._check_stop()
        reply = await client.request("turn/start", {"threadId": self._thread,
                                                          "input": [{"type": "text", "text": prompt}]})
        self._turn = str((reply.get("turn") or {}).get("id") or "")
        if not self._turn:
            result["error"] = "codex_turn_unstarted"
            return False
        if self._stopped:
            await self.interrupt()
        answer = ""
        fatal = ""
        while True:
            message = await asyncio.wait_for(client.next_notification(), TURN_TIMEOUT)
            method, params = message.get("method"), message.get("params") or {}
            if method == EXITED:
                result["error"] = "codex_app_server_exited"
                return False
            if params.get("threadId") not in (None, self._thread) or params.get("turnId") not in (None, self._turn):
                continue
            if method in ("item/started", "item/completed") and isinstance(params.get("item"), dict):
                item = params["item"]
                ours = params.get("threadId") == self._thread and params.get("turnId") == self._turn
                for event in map_item(method, item):
                    if (event["kind"] == "text" and ours and item.get("phase") in _ANSWER_PHASES
                            and item["text"].strip()):
                        answer = event["text"]
                    await emit(event)
            elif method == "item/agentMessage/delta" and params.get("delta"):
                await emit({"kind": "text_delta", "text": str(params["delta"])})  # the chat streams the answer
            elif method == "hook/completed" and isinstance(params.get("run"), dict):
                for event in map_hook(params["run"]):
                    await emit(event)
            elif method == "thread/tokenUsage/updated":
                token_usage = params.get("tokenUsage") or {}
                for key, value in usage_of(token_usage.get("last")).items():
                    usage[key] = usage.get(key, 0) + value
                if (context := context_of(token_usage)) is not None:
                    await emit(context)  # the chat's context meter
            elif method == "error" and not params.get("willRetry"):
                fatal = limit_code(params.get("error")) or error_kind(params.get("error"))
                await emit({"kind": "error", "message": fatal})
            elif method == "turn/completed":
                turn = params.get("turn") or {}
                if params.get("threadId") != self._thread or turn.get("id") != self._turn:
                    continue
                status = turn.get("status")
                status = status if status in _TURN_STATES else "unknown"
                if status == "completed" and answer and not fatal:
                    result["result_text"] = answer
                    return True
                if status == "failed" and fatal in ("", ERROR_OTHER):
                    kind = error_kind(turn.get("error"))
                    fatal = kind if kind != ERROR_OTHER else fatal
                result["error"] = (limit_code(turn.get("error")) or fatal
                                   or ("codex_turn_empty" if status == "completed" else f"codex_turn_{status}"))
                return False

    async def _server_request(self, method: str, params: dict[str, Any]) -> dict[str, Any]:
        if method == "item/commandExecution/requestApproval":
            verdict = await self._ask("Bash", {"command": str(params.get("command") or ""), "cwd": params.get("cwd"),
                                               "reason": params.get("reason")}, params)
            return {"decision": "accept" if verdict else "decline"}
        if method == "item/fileChange/requestApproval":
            verdict = await self._ask("apply_patch", {"reason": params.get("reason"),
                                                      "grant_root": params.get("grantRoot")}, params)
            return {"decision": "accept" if verdict else "decline"}
        if method == "item/permissions/requestApproval":
            requested = params.get("permissions") if isinstance(params.get("permissions"), dict) else {}
            verdict = await self._ask("RequestPermissions", {"permissions": requested,
                                                             "reason": params.get("reason")}, params)
            return {"permissions": requested if verdict else {}, "scope": "turn"}
        if method == "mcpServer/elicitation/request":
            meta = params.get("_meta") or {}
            if meta.get("codex_approval_kind") != "mcp_tool_call":
                return {"action": "decline"}
            tool = f"mcp__{params.get('serverName', '')}__{meta.get('tool_name', '')}"
            verdict = await self._ask(tool, meta.get("tool_params") or {})
            return {"action": "accept", "content": {}} if verdict else {"action": "decline"}
        raise UnknownServerRequestError(method)

    async def _ask(self, tool: str, tool_input: dict[str, Any], params: dict[str, Any] | None = None) -> bool:
        refused = self._read_only or (self._restricted and (params or {}).get("kind") == "writeStdin")
        refused = refused or local_decision_rules.runs_in_launcher_state(
            str((params or {}).get("cwd") or ""), self._state_root)
        if self._decide is None or self._stopped or refused:
            return False  # a plan turn never escalates; a restricted one sends no stdin, which passes no hook
        try:
            verdict, _message = await self._decide(tool, tool_input, str((params or {}).get("itemId") or ""))
        except Exception:  # noqa: BLE001 - an approval that could not be asked is a no
            return False
        return verdict in ("allow", "allow_job_edits") and not self._stopped

    async def interrupt(self) -> None:
        self._stopped = True
        client = self._client
        if client is None or not client.running or not self._turn:
            return
        try:
            await client.request("turn/interrupt", {"threadId": self._thread, "turnId": self._turn},
                                       timeout=INTERRUPT_TIMEOUT)
        except AppServerError:
            await self.disconnect()

    async def disconnect(self) -> None:
        self._stopped = True
        client, self._client = self._client, None
        if client is not None:
            await client.close()


__all__ = ["INTERRUPT_TIMEOUT", "TURN_TIMEOUT", "CodexStoppedError", "CodexTurns"]
