"""One editor (ACP) session: opened like a terminal session of ``octryx claude`` or ``octryx codex``, its turns
run by the engine's device turn driver with the same settings, hooks, hook signer, MCP servers and gateway."""

from __future__ import annotations

import argparse
import contextlib
import io
import os
import sys
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from types import SimpleNamespace
from typing import Any

from . import claude_lifecycle, cli_launch, codex_cli, launch_process, profile_choice, seat_status
from .acp_store import History
from .acp_updates import TurnView
from .codex_driver import CodexDriver
from .device_sdk import SdkDriver
from .device_session import PreparedSession
from .state import LocalState


class SessionRefusedError(Exception):
    pass


@dataclass
class EditorSession:
    session_id: str
    cwd: str
    prepared: PreparedSession | SimpleNamespace
    runtime: contextlib.ExitStack
    new_driver: Callable[[], Any] = SdkDriver
    notices: list[str] = field(default_factory=list)
    after_turn: Callable[[dict[str, Any]], str] | None = None
    driver: Any = None
    claude_session_id: str | None = None
    prompting: bool = False
    cancelled: bool = False
    view: TurnView = field(default_factory=TurnView)
    # Who and where it was opened: a later ``session/load`` must find the same.
    workspace_id: str = ""
    profile: str = ""
    user_id: str = ""
    history: History = field(default_factory=History)

    def close(self) -> None:
        self.runtime.close()


class _Tee(io.TextIOBase):
    def __init__(self, target: Any) -> None:
        self._target = target
        self.lines: list[str] = []

    def write(self, text: str) -> int:
        self.lines.extend(line for line in text.splitlines() if line.strip())
        return self._target.write(text)

    def flush(self) -> None:
        self._target.flush()

    def refusal(self) -> str:
        # ``cli_session.fail`` writes the reason last, right before the step returns.
        return self.lines[-1].removeprefix("octryx-claude: ") if self.lines else "session not started"


@contextlib.contextmanager
def _refusals_on_stderr() -> Iterator[_Tee]:
    # The launcher says why a session did not start on stderr only; the editor gets the same line as the error.
    tee = _Tee(sys.stderr)
    with contextlib.redirect_stderr(tee):
        yield tee


def open_session(args: argparse.Namespace, state: LocalState, cwd: str) -> EditorSession:
    # The session steps read the folder from the working directory (code intelligence, the run's branch);
    # the caller serializes the opens.
    os.chdir(cwd)
    with _refusals_on_stderr() as tee:
        session = cli_launch.open_session(args, [], state, "")
        if isinstance(session, int):
            raise SessionRefusedError(tee.refusal())
        with claude_lifecycle.startup(state, session.context) as handed_over:
            files = cli_launch.session_files(state, session, headless=False)
            if isinstance(files, int):
                raise SessionRefusedError(tee.refusal())
            handed_over()  # governed_runtime owns the session from here
    session_key = session.context.session_key
    runtime = _governed(cli_launch.governed_runtime(args, state, session, session_key),
                        cli_launch.SessionNotStartedError)
    sys.stderr.write(f"octryx-claude: editor session {session_key} | profile {session.profile} | workspace "
                     f"{session.workspace_label} | {session.delivery.summary()}\n")
    prepared = PreparedSession(
        session_key=session_key, cli_path=session.claude, settings_path=files.settings_path, mcp_path=files.mcp_path,
        env=files.env, profile=session.profile,
        extra={"plugin_dir": str(files.plugin_dir)} if files.plugin_dir else {},
    )
    editor = EditorSession(session_id=session_key, cwd=cwd, prepared=prepared, runtime=runtime,
                           workspace_id=session.workspace_id, profile=session.profile)
    if session.profile == launch_process.PROFILE_SEAT:
        if state.first_use("seat-login-notice"):
            editor.notices.append(_plain(cli_launch.SEAT_LOGIN_NOTICE))
        editor.after_turn = lambda result: seat_turn_notice(state, session_key, result)
    return editor


def open_codex_session(args: argparse.Namespace, state: LocalState, cwd: str) -> EditorSession:
    os.chdir(cwd)
    # Codex has no automatic profile choice: the person's own ChatGPT login only when asked for.
    codex_args = argparse.Namespace(workspace=args.workspace, work_item=args.work_item, model=args.model,
                                    profile="seat" if args.profile == launch_process.PROFILE_SEAT else "governed")
    with _refusals_on_stderr() as tee:
        opened = codex_cli.open_session(codex_args, state)
        if isinstance(opened, int):
            raise SessionRefusedError(tee.refusal())
    codex, context, prepared, label = opened
    runtime = _governed(codex_cli.governed_runtime(state, context), codex_cli.SessionNotStartedError)
    sys.stderr.write(f"octryx: editor session {context.session_key} | engine Codex | profile {prepared.profile} | "
                     f"workspace {label}\n")
    return EditorSession(session_id=context.session_key, cwd=cwd, prepared=prepared, runtime=runtime,
                         new_driver=lambda: CodexDriver(codex), view=TurnView(whole_texts=True),
                         workspace_id=context.workspace_id, profile=prepared.profile)


def _governed(runtime: contextlib.AbstractContextManager[None], refused: type[Exception]) -> contextlib.ExitStack:
    stack = contextlib.ExitStack()
    try:
        stack.enter_context(runtime)
    except refused as exc:
        stack.close()
        raise SessionRefusedError(str(exc)) from exc
    return stack


def _plain(lines: str) -> str:
    return "".join(line.removeprefix("octryx-claude: ") + "\n" for line in lines.splitlines())


def seat_turn_notice(state: LocalState, session_key: str, result: dict[str, Any]) -> str:
    # The terminal's seat bookkeeping per turn: a reached limit or a rejected login is recorded and said once,
    # and a seat that works lets ``--profile auto`` pick seat next time.
    limit = seat_status.turn_limit_code(result.get("error"))
    if limit and seat_status.session_failure(state, session_key) is None:
        seat_status.record_failure(state, session_key,
                                   seat_status.SeatFailure(seat_status.KIND_LIMIT_REACHED, limit, time.time()))
    if (failure := seat_status.take_unshown_failure(state, session_key)) is not None:
        return f"Octryx {seat_status.failure_message(failure)}\n"
    if result.get("status") == "success" and seat_status.session_failure(state, session_key) is None:
        profile_choice.mark_seat_session_ok(state)
    return ""


__all__ = [
    "EditorSession",
    "SessionRefusedError",
    "open_codex_session",
    "open_session",
    "seat_turn_notice",
]
