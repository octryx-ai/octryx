"""Close the registered gateway session even when Codex never reaches its first turn."""

from __future__ import annotations

import contextlib
import sys
from collections.abc import Iterator
from dataclasses import dataclass

import httpx

from . import platform, presence_heartbeat
from .platform import SessionContext
from .state import LocalState

FINALIZE_TIMEOUT = 5.0


@dataclass
class Outcome:
    reason: str = "process_exit"

    def exited(self, code: int) -> int:
        if code == 0:
            self.reason = "process_exit"
        else:
            self.reason = "cancelled" if code in (129, 130, 131, 143) else "process_error"
        return code

    def turn_finished(self, status: str | None, *, cancelled: bool) -> None:
        if cancelled:
            self.reason = "cancelled"
        else:
            self.reason = "process_exit" if status == "success" else "process_error"


def finalize(state: LocalState, context: SessionContext, reason: str = "process_error") -> None:
    try:
        with httpx.Client() as http:
            result = platform.call_control_plane(
                state, context, "POST", "/sessions/finalize", http=http, timeout=FINALIZE_TIMEOUT,
                body={"end_reason": reason}, retry=True)
        if result.outcome == "ok" and result.state == "finalized":
            return
    except Exception:  # noqa: BLE001 - preserve the child exit code, never print transport details
        pass
    sys.stderr.write("octryx: Codex session finalization failed\n")


@contextlib.contextmanager
def lifetime(state: LocalState, context: SessionContext) -> Iterator[Outcome]:
    outcome = Outcome()
    try:
        with presence_heartbeat.running(state, context):
            yield outcome
    except BaseException:
        outcome.reason = "process_error"
        raise
    finally:
        finalize(state, context, outcome.reason)
