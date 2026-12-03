"""The reviewer on the run's person's own seat: a separate, tool-less device turn."""

from __future__ import annotations

import contextlib
import logging
import time
from collections.abc import Awaitable, Callable, Iterator
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import flag_modified

from ....models import DeviceJob, Session, User, UserDevice, WorkflowRun
from ...agent_gateway.engine_keys import ENGINE_CLAUDE_CODE, ENGINE_CODEX
from ...agent_gateway.review_keys import ROUTE_SEAT
from ...devices import seat_call
from ...devices.seat_call import (
    ANSWER_KEY,
    CALL_TIMEOUT_SECONDS,
    PURPOSE_KEY,
    REQUEST_KEY,
    REVIEW_PURPOSE,
    SeatCallError,
)
from ...devices.seat_call import wait_a_moment as _wait_a_moment
from ..records import record_event
from .model import ReviewAnswer, answer_object, call_usage
from .seat_person import SOURCE_REQUESTER, folderless_devices

logger = logging.getLogger(__name__)

RUN_KEY = "review_of_run"
GATEWAY_REVIEW_JOB_KEY = "review_job_id"
EVENT_SEAT_SESSION = "review_seat_session"
EVENT_SEAT_FALLBACK = "review_seat_fallback"
REASON_BUDGET = "workflow_run_budget_exhausted"
# How often a waiting attempt says it is alive (well below runner.STALE_ATTEMPT_MINUTES).
HEARTBEAT_SECONDS = 60.0
TURN_PROMPT = ("Independent review of a workflow run. The launcher fetches the reviewer's request from the platform "
               "and answers it with one tool-less model call.")
SEAT_PROVIDERS = {"claude_code": "anthropic_seat", ENGINE_CODEX: "openai_codex_seat"}


class SeatReviewUnavailableError(SeatCallError):
    label = "seat review"


@contextlib.contextmanager
def _as_review_error() -> Iterator[None]:
    try:
        yield
    except SeatCallError as error:
        raise SeatReviewUnavailableError(error.reason) from error


async def seat_device(db: AsyncSession, run: WorkflowRun, *, engine: str = ENGINE_CLAUDE_CODE,
                      user: User | None = None, review_call: bool = False) -> tuple[UserDevice, str] | str:
    from ..runtime_target.auto import _known_folders, _usable_devices, seat_exhausted
    from ..runtime_target.target import KIND_DEVICE, stored_target

    if user is None:
        user = await db.get(User, run.requested_by) if run.requested_by else None
    if user is None:
        return "seat_no_person"
    if await seat_exhausted(db, user.id):
        return "seat_usage_limit"
    target = stored_target(run) or {}
    candidates: list[tuple[UserDevice, str]] = []
    if target.get("kind") == KIND_DEVICE and target.get("device_id") and target.get("folder"):
        device = await db.get(UserDevice, str(target["device_id"]))
        if device is not None and device.owner_user_id == user.id:
            candidates.append((device, str(target["folder"])))
    candidates += [pair for pair in await _usable_devices(db, user, await _known_folders(db, user.id, run.repository))
                   if all(pair[0].id != known.id for known, _ in candidates)]
    if review_call:
        candidates += await folderless_devices(db, user, [device for device, _ in candidates])
    return await seat_call.choose_seat(db, candidates, engine=engine)


class SeatReviewModel:
    runtime_shared = False

    def __init__(self, db: AsyncSession, run: WorkflowRun, choice: Any, device: UserDevice, folder: str, *,
                 sleep: Callable[[float], Awaitable[Any]] | None = None, clock: Callable[[], float] = time.monotonic,
                 timeout: float = CALL_TIMEOUT_SECONDS, person_id: str | None = None,
                 source: str = SOURCE_REQUESTER) -> None:
        self._db, self._run, self._choice = db, run, choice
        self._device, self._folder = device, folder
        # Whose seat: the device's owner, who owns the review thread too (the dispatch gate asks for both).
        self._person_id, self._source = person_id or run.requested_by, source
        self._sleep, self._clock, self._timeout = sleep or _wait_a_moment, clock, timeout
        self._thread: Session | None = None

    async def _review_thread(self) -> Session:
        if self._thread is None:
            thread = await seat_call.open_thread(self._db, person_id=self._person_id, project_id=self._run.project_id,
                                                 metadata={PURPOSE_KEY: REVIEW_PURPOSE, RUN_KEY: self._run.id,
                                                           "title": "Independent review"})
            self._thread = thread
            record_event(self._db, self._run, EVENT_SEAT_SESSION, node_id=self._run.current_node_id, detail={
                "thread_id": thread.id, "device_id": self._device.id, "model": self._choice.model,
                "engine": self._choice.engine, "seat_user_id": self._person_id, "seat_source": self._source})
        return self._thread

    async def answer(self, *, system: str, user: str, images: list[Any] | None = None) -> ReviewAnswer:
        job, thread = await self.start(system=system, user=user, images=images)
        return await self.finish(job, thread)

    async def start(self, *, system: str, user: str, images: list[Any] | None = None) -> tuple[DeviceJob, Session]:
        thread = await self._review_thread()
        with _as_review_error():
            # The run's engine: a Codex run is reviewed by Codex, never the other way.
            job = await seat_call.start_call(
                self._db, person_id=self._person_id, device=self._device, folder=self._folder, thread=thread,
                prompt=TURN_PROMPT, system=system, user=user, images=images, model=self._choice.model,
                engine=self._choice.engine)
        return job, thread

    async def finish(self, job: DeviceJob, thread: Session) -> ReviewAnswer:
        with _as_review_error():
            answered = await seat_call.finish_call(self._db, job, thread, timeout=self._timeout, sleep=self._sleep,
                                                   clock=self._clock, beat=(HEARTBEAT_SECONDS, self._heartbeat))
        usage = dict(answered.get("usage") or {})
        model = str(answered.get("model") or job.model or self._choice.model)[:200]
        return ReviewAnswer(answer_object(str(answered.get("text") or "")), call_usage(
            model, SEAT_PROVIDERS.get(self._choice.engine, "seat"), ROUTE_SEAT,
            int(usage.get("input_tokens") or 0), int(usage.get("output_tokens") or 0), route=ROUTE_SEAT))

    async def _heartbeat(self) -> None:
        await _keep_attempt_alive(self._db, self._run)


async def _keep_attempt_alive(db: AsyncSession, run: WorkflowRun) -> None:
    # Moving started_at keeps the review sweep from starting a still-running attempt again next to itself.
    from ....time_utils import utc_now

    await db.refresh(run)
    state = dict(run.node_state or {})
    waiting = dict(state.get("waiting") or {})
    if not waiting.get("started_at"):
        return
    run.node_state = {**state, "waiting": {**waiting, "started_at": utc_now().isoformat()}}
    flag_modified(run, "node_state")
    await db.commit()


__all__ = ["ANSWER_KEY", "EVENT_SEAT_FALLBACK", "EVENT_SEAT_SESSION", "REQUEST_KEY", "REVIEW_PURPOSE",
           "SeatReviewModel", "SeatReviewUnavailableError", "seat_device"]
