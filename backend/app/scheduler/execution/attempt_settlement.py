"""Close a claim whose own session failed: fresh sessions, bounded retries, then the ownership sweep."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from sqlalchemy.exc import DataError, IntegrityError, StatementError

from ...models import Task, TaskQueueEntry, TaskRun
from ...services.error_facts import error_text
from ...services.runtime_ownership.unsettled_attempts import hand_over
from ..dispatch.claims import QueueClaim
from ..dispatch.completion import (
    SupersededAttemptError,
    defer_attempt,
    finish_attempt,
    finish_interrupted_attempt,
)
from .task_run_kinds import _Outcome

logger = logging.getLogger(__name__)

RETRY_DELAYS = (0.2, 1.0)
SESSION_SECONDS = 10


@dataclass(frozen=True)
class AttemptResult:

    fields: dict[str, Any]
    outcome: _Outcome

    @classmethod
    def of(cls, run: TaskRun, outcome: _Outcome) -> AttemptResult:
        names = ("status", "error", "output", "session_id", "steps_log_json", "started_at")
        return cls({name: getattr(run, name) for name in names}, outcome)

    @classmethod
    def failed(cls, code: str, exc: BaseException) -> AttemptResult:
        return cls({"status": "error", "error": error_text(code, exc)}, _Outcome())

    def apply(self, run: TaskRun) -> None:
        for name, value in self.fields.items():
            setattr(run, name, value)
        if "output" not in self.fields:
            run.output = {**dict(run.output or {}), "status": "error", "task_error": self.fields["error"]}


class CompletionError(Exception):

    def __init__(self, result: AttemptResult) -> None:
        super().__init__("attempt completion failed")
        self.result = result


def _unwritable(exc: Exception) -> bool:
    # The database refused the values themselves, so repeating them cannot succeed.
    return isinstance(exc, (IntegrityError, DataError)) or type(exc) is StatementError


@dataclass
class Settlement:
    scheduler: Any
    task_id: str
    claim: QueueClaim
    queue_domain: str | None
    result: AttemptResult | None  # None: the attempt never began and returns to the queue
    follow_up: Callable[..., Awaitable[None]]
    publish: bool = True

    def _session(self):
        return self.scheduler._get_session_factory()()

    async def _close(self) -> bool:
        async with asyncio.timeout(SESSION_SECONDS), self._session() as db:
            if self.result is None:
                await defer_attempt(db, self.claim, self.task_id)
                return True
            run = await db.get(TaskRun, self.claim.run_id)
            if run is None:
                return False
            self.result.apply(run)
            try:
                await finish_attempt(db, self.claim, run, self.queue_domain or "any")
            except SupersededAttemptError:
                await db.rollback()
                return await self._close_interrupted(db)
            await db.commit()
            return True

    async def _close_interrupted(self, db) -> bool:
        if "output" not in self.result.fields:
            return False  # the attempt broke off: the sweep's verdict already says so
        publish = await finish_interrupted_attempt(db, self.claim, self.result.apply)
        if publish is None:
            await db.rollback()
            return False
        await db.commit()
        self.publish = publish
        return True

    async def _try_close(self) -> bool:
        try:
            return await self._close()
        except Exception as exc:
            if self.result is not None and _unwritable(exc):
                self.result = AttemptResult.failed("task_result_unwritable", exc)
            raise

    async def _publish(self) -> None:
        if self.result is None or not self.publish:
            return
        try:
            async with self._session() as db:
                task = await db.get(Task, self.task_id)
                run = await db.get(TaskRun, self.claim.run_id)
                entry = await db.get(TaskQueueEntry, self.claim.entry_id)
                await self.follow_up(db, task, run, entry, self.result.outcome)
        except Exception:  # noqa: BLE001 - the claim is closed; a repeat could deliver the result twice
            logger.exception("[scheduler] Follow-up of settled run %s failed", self.claim.run_id)

    async def _resume(self) -> None:
        if await self._try_close():
            # Delivery can be slow and must not hold up the sweep, which also renews the process lease.
            self.scheduler._spawn_execution(self._publish())

    async def settle(self) -> bool:
        closed = None
        try:
            for delay in (*RETRY_DELAYS, None):
                try:
                    closed = await self._try_close()
                    break
                except Exception as exc:  # noqa: BLE001 - every failure is retried, then handed over
                    logger.warning("[scheduler] Closing run %s failed (%s)", self.claim.run_id, type(exc).__name__)
                if delay is not None:
                    await asyncio.sleep(delay)
        finally:
            if closed is None:  # also when cancelled between two tries
                hand_over((self.claim.entry_id, self.claim.generation), self._resume)
        if closed:
            await self._publish()
        return bool(closed)


async def discard_session(db) -> None:
    try:
        async with asyncio.timeout(SESSION_SECONDS):
            await db.rollback()
    except Exception as exc:  # noqa: BLE001 - a connection that cannot roll back is dropped
        logger.warning("[scheduler] Rollback failed (%s); dropping the connection", type(exc).__name__)
        await db.invalidate()
