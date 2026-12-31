"""A device turn on OpenAI Codex (``codex app-server``): it starts only with the launcher's own hooks, settings and
platform tools in effect (``codex_trust``), and its approvals go to the chat."""

from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path
from typing import Any

from . import codex_readiness, codex_sandbox, codex_trust
from .codex_appserver import AppServerClient, AppServerError
from .codex_config import (
    ENV_WRAPPER,
    environment,
    guard_command,
    hook_declarations,
    hook_path,
    prepare_home,
    shell_environment,
)
from .codex_errors import error_kind
from .codex_events import limit_code, rollout_rate_limits
from .codex_executable import (
    CODEX_PATH_ENV,
    MIN_VERSION,
    CodexUnavailableError,
    parse_version,
    resolve_codex,
    update_command,
)
from .codex_readiness import MCP_READY_SECONDS
from .codex_sandbox import CONFIG_APPROVAL, read_only_turn, restricted_turn, thread_approval, turn_sandbox
from .codex_turn import INTERRUPT_TIMEOUT, TURN_TIMEOUT, CodexStoppedError, CodexTurns
from .device_sdk import DriverStartError
from .device_sdk_events import _clip
from .runner import agent_command

ENGINE = "codex"
HEARTBEAT_SECONDS = 60.0
COMPACT_PROMPT = "/compact"
MCP_READY_POLL_SECONDS = 0.25
# The platform's verification states that let a turn end (needs_configuration: not set up; the turn is not held).
_STOP_PASSED = ("passed", "not_applicable", "needs_configuration")
# The driver limits continuations independently of the Stop hook.
MAX_STOP_CONTINUATIONS = 5  # the gateway token lives longer; Codex asks again well before it ends


class CodexDriver(CodexTurns):
    def __init__(self, codex_path: str | None = None) -> None:
        super().__init__()
        self._codex = codex_path
        self._wrapper = ""
        self._chain: list[Path] = []
        self._chain_files: list[Path] = []
        self._chain_hashes: dict[str, str] = {}

    async def run_turn(self, prepared: Any, *, cwd: str, prompt: str, resume: str | None, fork: bool = False,
                       decide: Any = None, emit: Any) -> dict[str, Any]:
        if fork:
            raise DriverStartError("codex_fork_unsupported")
        try:
            codex = self._codex or await asyncio.to_thread(resolve_codex, prepared.env)
        except CodexUnavailableError as exc:
            raise DriverStartError(exc.code) from None
        self._decide = decide
        result: dict[str, Any] = {"status": "error", "result_text": "", "claude_session_id": resume, "engine": ENGINE}
        usage: dict[str, int] = {}
        home: Path | None = None
        beat = asyncio.create_task(self._heartbeat(emit, result))
        try:
            self._check_stop()
            sandbox = turn_sandbox(prepared)
            self._read_only, self._restricted = read_only_turn(prepared), restricted_turn(prepared)
            home = await asyncio.to_thread(prepare_home, prepared, sandboxed=sandbox == "workspace-write",
                                           device_turn=True)
            folders = await asyncio.to_thread(codex_trust.repository_folders, cwd)
            await asyncio.to_thread(codex_trust.untrust_folders, home / "config.toml", folders)
            self._wrapper = str(home / ENV_WRAPPER)
            self._state_root = str(prepared.env.get("OCTRYX_CLAUDE_HOME") or "")
            # What the launcher wrote is checked again before every round: the Stop's replay runs repository
            # tools outside Codex's sandbox.
            from . import codex_hook_guard  # noqa: PLC0415

            self._chain_files = [home / "config.toml", home / ENV_WRAPPER, Path(codex_hook_guard.__file__)]
            self._chain_hashes = await asyncio.to_thread(codex_trust.content_hashes, self._chain_files)
            self._chain = hook_chain(home, prepared)
            await self._preflight(home, cwd=cwd, sandbox=sandbox, emit=emit)
            await self._open(codex, prepared, home, cwd=cwd, resume=resume, sandbox=sandbox, emit=emit)
            result["claude_session_id"] = self._thread
            await emit({"kind": "session", "claude_session_id": self._thread})
            if prompt.strip() == COMPACT_PROMPT:  # as in Claude Code: the thread's context is compacted
                ok = await self._compact(emit=emit, result=result, usage=usage)
            else:
                ok = await self._rounds(prepared, cwd=cwd, prompt=prompt, emit=emit, result=result, usage=usage)
        except AppServerError as exc:
            result["error"] = f"codex_app_server_{exc.method.replace('/', '_')}"
            ok = False
        except CodexStoppedError:
            result["error"] = "codex_stopped"
            ok = False
        finally:
            beat.cancel()
            await self.disconnect()
        if usage:
            result["usage"] = usage
        result["status"] = "success" if ok else "error"
        if prepared.extra.get("codex_seat") and self._thread and home is not None:
            limits = await asyncio.to_thread(rollout_rate_limits, home / "sessions", self._thread)
            if limits:
                result["seat_rate_limits"] = limits
        return result

    async def _open(self, codex: str, prepared: Any, home: Path, *, cwd: str, resume: str | None, sandbox: str,
                    emit: Any) -> None:
        env = environment(prepared, home)
        config = home / "config.toml"
        client = self._client = AppServerClient([*agent_command(), codex, "app-server"], env=env, cwd=cwd,
                                                on_request=self._server_request)
        await client.start()
        self._check_stop()
        code, reason = codex_trust.hooks_refusal(
            await client.request("hooks/list", {"cwds": [cwd]}), config,
            hook_declarations(str(home / ENV_WRAPPER), guarded=True))
        if code:
            await self._refuse(emit, code, reason)
        approval = thread_approval(prepared)
        expected = codex_trust.launcher_servers(config)
        servers = set(expected)
        reason = codex_trust.layers_refusal(
            await client.request("config/read", {"cwd": cwd, "includeLayers": True}),
            mcp_servers=expected, approval=CONFIG_APPROVAL, sandbox=sandbox, restricted=self._restricted)
        if reason:
            await self._refuse(emit, "codex_repository_config_active", reason)
        self._check_stop()
        # Thread overrides rank above any repository layer that might still load.
        own, permissions = codex_sandbox.thread_permissions(prepared, sandbox)
        settings = {"cwd": cwd, "approvalPolicy": approval, "approvalsReviewer": "user", **own,
                    "config": {"shell_environment_policy": shell_environment(prepared), **permissions,
                               **{f"mcp_servers.{name}.enabled": True for name in servers}}}
        if resume:
            reply = await client.request("thread/resume", {"threadId": resume, **settings})
        else:
            reply = await client.request("thread/start", settings)
        self._thread = str((reply.get("thread") or {}).get("id") or "")
        if (not self._thread or reply.get("approvalPolicy") != approval or reply.get("approvalsReviewer") != "user"
                or not codex_sandbox.thread_took(reply, prepared, sandbox)):
            await self._refuse(emit, "codex_thread_settings_mismatch", "thread_settings")
        roots = codex_trust.sandbox_roots(reply.get("sandbox") or {}, cwd)
        if sandbox == "workspace-write" and codex_trust.writable_in_sandbox(self._chain, roots):
            await self._refuse(emit, "codex_hook_chain_writable", "thread_sandbox_root")
        code, reason = codex_trust.hooks_refusal(
            await client.request("hooks/list", {"threadId": self._thread}), config,
            hook_declarations(str(home / ENV_WRAPPER), guarded=True))
        if code:
            await self._refuse(emit, code, reason)
        origin = codex_readiness.canonical_origin(str((prepared.extra.get("gateway") or {}).get("base_url") or ""))
        code, reason = await codex_readiness.thread_refusal(
            client, thread=self._thread, servers=servers, origin=origin, check_stop=self._check_stop,
            timeout=MCP_READY_SECONDS, poll=MCP_READY_POLL_SECONDS,
            needed=frozenset(prepared.extra.get("phase_knowledge", ())))
        if code:
            await self._refuse(emit, code, reason)

    async def _preflight(self, home: Path, *, cwd: str, sandbox: str, emit: Any) -> None:
        # Codex lets a call run when it cannot start the hook: the guard must run before the turn may start.
        if not await asyncio.to_thread(codex_trust.guard_runs, guard_command(str(home / ENV_WRAPPER))):
            await self._refuse(emit, "codex_hook_guard_unavailable", "guard_probe")
        if sandbox == "workspace-write" and codex_trust.writable_in_sandbox(self._chain,
                                                                         codex_trust.sandbox_roots({}, cwd)):
            await self._refuse(emit, "codex_hook_chain_writable", "sandbox_root")

    async def _refuse(self, emit: Any, code: str, reason: str) -> None:
        await emit({"kind": "error", "message": f"{code}: {reason}"})
        raise DriverStartError(code)

    async def _rounds(self, prepared: Any, *, cwd: str, prompt: str, emit: Any, result: dict[str, Any],
                      usage: dict[str, int]) -> bool:
        from . import answer_quality, plain_driver  # noqa: PLC0415

        folder = await asyncio.to_thread(answer_quality.begin_job, prepared, prompt)
        prompt = answer_quality.guide_job(prompt)
        kept: dict[str, str] = {}
        try:
            for _round in range(MAX_STOP_CONTINUATIONS + 1):
                await asyncio.to_thread(plain_driver.discard_deferred_stop, prepared)
                if self._chain_hashes != await asyncio.to_thread(codex_trust.content_hashes, self._chain_files):
                    result["error"] = "codex_hook_chain_changed"
                    return False
                if not await self._turn_once(prompt, emit=emit, result=result, usage=usage):
                    return False
                captured = await asyncio.to_thread(plain_driver.deferred_stop_input, prepared) or {}
                if not self._ours(captured):
                    result["error"] = "codex_stop_unjudged"
                    return False
                reason = await asyncio.to_thread(answer_quality.check_job, folder, result, kept)
                self._check_stop()
                if reason is not None:
                    if not reason:
                        return False
                    prompt = reason
                    result["result_text"] = ""
                    continue
                await asyncio.to_thread(plain_driver.discard_stop_verdict, prepared)
                answer, judged = await asyncio.to_thread(plain_driver.judged_stop, prepared, cwd, self._wrapper,
                                                         agent_command())
                verdict = await asyncio.to_thread(plain_driver.stop_verdict, prepared)
                self._check_stop()
                reason = str((answer or {}).get("reason") or "").strip()
                if not judged or not self._ours(verdict) or verdict.get("outcome") != "ok":
                    result["error"] = "codex_stop_unjudged"
                    return False
                if verdict.get("state") in _STOP_PASSED:
                    notice = str((answer or {}).get("systemMessage") or "").strip()
                    if notice:
                        await emit({"kind": "text", "text": _clip(notice, 2000)})
                    return True
                if not verdict.get("blocked") or (answer or {}).get("decision") != "block" or not reason:
                    capped = verdict.get("state") == "blocked" and not verdict.get("blocked")
                    result["error"] = "codex_stop_unverified" if capped else "codex_stop_unjudged"
                    return False
                await emit({"kind": "text", "text": _clip(f"Octryx: {reason}", 2000)})
                prompt = reason
            result["error"] = "codex_stop_continuations_exhausted"
            return False
        finally:
            if folder is not None:
                await asyncio.to_thread(answer_quality.finish, folder)

    def _ours(self, record: dict[str, Any]) -> bool:
        return bool(self._thread) and record.get("session_id") == self._thread and record.get("turn_id") == self._turn

    @staticmethod
    async def _heartbeat(emit: Any, result: dict[str, Any]) -> None:
        # The platform ends a turn that is silent for 10 minutes; a long model call or command prints nothing.
        while True:
            await asyncio.sleep(HEARTBEAT_SECONDS)
            thread = result.get("claude_session_id")
            await emit({"kind": "session", "claude_session_id": thread} if thread else {"kind": "heartbeat"})


def hook_chain(home: Path, prepared: Any) -> list[Path]:
    from . import codex_hook_guard  # noqa: PLC0415

    package = Path(codex_trust.__file__).parent
    folders = [Path(folder) for folder in hook_path(prepared).split(os.pathsep) if folder]
    return [home, Path(sys.executable), package, Path(codex_hook_guard.__file__), Path("/bin/sh"), *folders]


def runs_codex(offer: dict[str, Any]) -> bool:
    return str(offer.get("engine") or "") == ENGINE


__all__ = [
    "CODEX_PATH_ENV",
    "INTERRUPT_TIMEOUT",
    "MIN_VERSION",
    "TURN_TIMEOUT",
    "CodexDriver",
    "CodexUnavailableError",
    "error_kind",
    "limit_code",
    "parse_version",
    "update_command",
    "resolve_codex",
    "runs_codex",
]
