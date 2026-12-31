"""Report how a registered Claude Code session ended; its SessionEnd hook only delivers the digest."""

from __future__ import annotations

import contextlib
import sys
from collections.abc import Callable, Iterator

import httpx

from .codex_lifecycle import Outcome
from .platform import SessionContext, call_control_plane
from .state import LocalState

FINALIZE_TIMEOUT = 5.0


def finalize(state: LocalState, context: SessionContext, reason: str = "process_error") -> None:
    try:
        # Sent after the hook too: it cannot see the exit code, and without an outcome the session stays unconfirmed.
        with httpx.Client() as http:
            result = call_control_plane(state, context, "POST", "/sessions/finalize", http=http,
                                        timeout=FINALIZE_TIMEOUT, body={"end_reason": reason}, retry=True)
        if result.outcome == "ok" and result.state == "finalized":
            return
    except Exception:  # noqa: BLE001 - preserve the child exit code, never print transport details
        pass
    sys.stderr.write("octryx-claude: session finalization failed\n")


@contextlib.contextmanager
def startup(state: LocalState, context: SessionContext) -> Iterator[Callable[[], object]]:
    # Calling the result transfers responsibility for finalization to the next owner.
    with contextlib.ExitStack() as stack:
        stack.callback(finalize, state, context)
        yield stack.pop_all


@contextlib.contextmanager
def lifetime(state: LocalState, context: SessionContext) -> Iterator[Outcome]:
    outcome = Outcome()
    try:
        yield outcome
    except BaseException:
        outcome.reason = "process_error"
        raise
    finally:
        finalize(state, context, outcome.reason)


__all__ = ["finalize", "lifetime", "startup"]
