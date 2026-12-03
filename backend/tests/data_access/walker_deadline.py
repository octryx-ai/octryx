"""The walker's wait for one answer: a hang fails it, a slow host does not; the slowest answer is kept per worker."""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass

# A request that hangs waits on something that never comes (a lock, an outbound call) and spends no CPU in this
# worker; on a starved host it keeps spending CPU, only slowly (batch 60/65b: 13-20 s per answer under foreign builds).
# Progress is measured per poll, so the poll's own CPU never adds up to progress.
STALL_SECONDS = 15
POLL_SECONDS = 0.5
CPU_PER_POLL_SECONDS = 0.01
CEILING_SECONDS = 120


class StalledError(TimeoutError):
    pass


@dataclass
class Slowest:
    seconds: float = 0.0
    path: str = ""
    caller: str = ""

    def note(self, seconds: float, path: str, caller: str | None) -> None:
        if seconds > self.seconds:
            self.seconds, self.path, self.caller = seconds, path, caller or "anonymous"

    def __str__(self) -> str:
        return f"{self.path} as {self.caller}: {self.seconds:.2f}s"


SLOWEST = Slowest()


async def until_answered(request, path: str, caller: str | None):
    task = asyncio.ensure_future(request)
    started = last_progress = time.monotonic()
    cpu = time.process_time()
    while not task.done():
        await asyncio.wait({task}, timeout=POLL_SECONDS)
        now, spent = time.monotonic(), time.process_time()
        if spent - cpu >= CPU_PER_POLL_SECONDS:
            last_progress = now
        cpu = spent
        if not task.done() and (now - last_progress > STALL_SECONDS or now - started > CEILING_SECONDS):
            task.cancel()
            stalled = now - last_progress > STALL_SECONDS
            raise StalledError(f"no progress for {STALL_SECONDS}s" if stalled else f"no answer in {CEILING_SECONDS}s")
    SLOWEST.note(time.monotonic() - started, path, caller)
    return task.result()
