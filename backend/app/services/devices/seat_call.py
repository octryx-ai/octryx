"""One tool-less model call on a person's own seat: a device turn on a fresh thread whose launcher reads the request and
answers it through the seat-call control plane (``workflow_runs.review.seat_control``)."""

from __future__ import annotations

import asyncio
import base64
import contextlib
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import flag_modified

from ...models import DeviceJob, Session, User, UserDevice
from ..agent_gateway.review_keys import ROUTE_SEAT

PURPOSE_KEY = "purpose"
REQUEST_KEY = "review_request"
ANSWER_KEY = "review_answer"
REVIEW_PURPOSE = "workflow_run_review"
FLOW_GENERATION_PURPOSE = "flow_generation"
# Every purpose here speaks the reviewer's protocol to the launcher: the offer says ``review_call``, tools are denied.
SEAT_CALL_PURPOSES = frozenset({REVIEW_PURPOSE, FLOW_GENERATION_PURPOSE})
CALL_TIMEOUT_SECONDS = 300
POLL_SECONDS = 2.0
FINISHED_JOB_STATUSES = ("rejected", "failed", "device_lost", "closed")
FAILED_TURN_STATES = ("rejected", "cancelled", "failed")
SEAT_TURN_PROMPT = ("A tool-less model call on this seat. The launcher fetches the request from the platform and "
                    "answers it with one model call.")

Beat = tuple[float, Callable[[], Awaitable[Any]]]  # (every seconds, what keeps the waiting caller alive)


class SeatCallError(Exception):
    label = "seat call"

    def __init__(self, reason: str, *, state: str = "") -> None:
        super().__init__(f"{self.label} unavailable: {reason}")
        self.reason, self.state = reason, state  # state: the dispatch gate's, for a refused turn


@dataclass(frozen=True, slots=True)
class SeatCallAnswer:
    text: str
    usage: dict[str, int] = field(default_factory=dict)
    model: str = ""


def is_seat_call_thread(session: Session | None) -> bool:
    return session is not None and dict(session.metadata_ or {}).get(PURPOSE_KEY) in SEAT_CALL_PURPOSES


def encoded_images(images: list[Any] | None) -> list[dict[str, str]]:
    return [{"name": str(screen.name), "media_type": str(screen.media_type),
             "data": base64.b64encode(screen.data).decode()} for screen in images or []]


async def wait_a_moment(seconds: float) -> None:
    await asyncio.sleep(seconds)


async def choose_seat(db: AsyncSession, candidates: list[tuple[UserDevice, str]], *,
                      engine: str) -> tuple[UserDevice, str] | str:
    from .hub import device_hub
    from .seat_quota import seat_limited_until

    reason = "seat_no_device"
    for device, folder in candidates:
        if ROUTE_SEAT not in [str(item) for item in device.profiles or []]:
            reason = "seat_profile_not_on_device"
            continue
        if device.paused or not device_hub.reachable(device):
            reason = "seat_device_offline"
            continue
        # The call's engine only: a Claude seat at its limit does not hold back the Codex seat.
        if await seat_limited_until(db, device.id, engine=engine) is not None:
            reason = "seat_usage_limit"
            continue
        return device, folder
    return reason


async def person_seat(db: AsyncSession, person: User, *, engine: str) -> tuple[UserDevice, str] | str:
    # Only the person's own devices: the server runner pool never serves a seat call.
    from .seat_availability import folderless_devices, seat_exhausted

    if await seat_exhausted(db, person.id):
        return "seat_usage_limit"
    return await choose_seat(db, await folderless_devices(db, person, []), engine=engine)


async def open_thread(db: AsyncSession, *, person_id: str, project_id: str | None,
                      metadata: dict[str, Any]) -> Session:
    thread = Session(user_id=person_id, project_id=project_id, status="active", origin="chat", metadata_=metadata)
    db.add(thread)
    await db.flush()
    return thread


async def start_call(db: AsyncSession, *, person_id: str, device: UserDevice, folder: str, thread: Session,
                     prompt: str, system: str, user: str, model: str, engine: str,
                     images: list[Any] | None = None) -> DeviceJob:
    from .chat_turn import DeviceTurnStarted, start_device_turn

    # The device's last_seen_at moves every few seconds and the dispatch gate reads it from this session: read it
    # again right before the turn.
    await db.refresh(device)
    started = await start_device_turn(
        db, user_id=person_id, prompt=prompt, session_id=thread.id, fresh_session=True,
        target={"kind": "device", "device_id": device.id, "folder": folder, "profile": ROUTE_SEAT, "model": model})
    if not isinstance(started, DeviceTurnStarted):
        await db.commit()  # the thread stays: the caller shows that the seat was tried
        raise SeatCallError(f"seat_refused:{started.reason}", state=str(getattr(started, "state", "") or ""))
    job = await db.get(DeviceJob, started.job_id)
    job.engine = engine  # the caller's engine: a Codex caller is answered by Codex, never the other way
    metadata = {key: value for key, value in dict(thread.metadata_ or {}).items() if key != ANSWER_KEY}
    thread.metadata_ = {**metadata, REQUEST_KEY: {
        "turn_id": job.turn_id, "system": system, "user": user, "images": encoded_images(images),
        "model": model, "engine": engine}}
    flag_modified(thread, "metadata_")
    await db.commit()
    return job


async def finish_call(db: AsyncSession, job: DeviceJob, thread: Session, *, timeout: float,
                      sleep: Callable[[float], Awaitable[Any]], clock: Callable[[], float],
                      beat: Beat | None = None, release: bool = False) -> dict[str, Any]:
    try:
        return await _wait(db, job, thread, timeout=timeout, sleep=sleep, clock=clock, beat=beat, release=release)
    finally:
        metadata = dict(thread.metadata_ or {})
        metadata.pop(REQUEST_KEY, None)
        metadata.pop(ANSWER_KEY, None)
        thread.metadata_ = metadata
        flag_modified(thread, "metadata_")
        await db.commit()


def _ended_call(job: DeviceJob, thread: Session, turn_id: str | None) -> dict[str, Any] | None:
    if job.turn_id != turn_id or job.status in FINISHED_JOB_STATUSES or job.turn_state in FAILED_TURN_STATES:
        raise SeatCallError(f"seat_turn_failed:{job.status_reason or job.status}")
    if job.turn_state != "done":
        return None
    answer = dict(thread.metadata_ or {}).get(ANSWER_KEY)
    if isinstance(answer, dict) and answer.get("turn_id") == turn_id:
        return answer
    raise SeatCallError(f"seat_turn_failed:{job.status_reason or 'no_answer'}")


async def _wait(db: AsyncSession, job: DeviceJob, thread: Session, *, timeout: float,
                sleep: Callable[[float], Awaitable[Any]], clock: Callable[[], float],
                beat: Beat | None, release: bool) -> dict[str, Any]:
    from .job_state import DeviceJobError
    from .jobs import request_stop

    turn_id, deadline = job.turn_id, clock() + timeout
    last_beat = clock()
    while True:
        if release:
            await db.commit()  # a request waiting on a seat holds no pooled connection while it sleeps
        await sleep(POLL_SECONDS)
        if beat is not None and clock() - last_beat >= beat[0]:
            last_beat = clock()
            await beat[1]()
        expired = clock() >= deadline
        # Locked at the deadline: an answer committed meanwhile is taken, and only this call's turn is stopped.
        await db.refresh(job, with_for_update=True if expired else None)
        await db.refresh(thread)
        if (answer := _ended_call(job, thread, turn_id)) is not None:
            return answer
        if expired:
            with contextlib.suppress(DeviceJobError):
                await request_stop(db, job, actor_id=job.owner_user_id)
            await db.commit()
            raise SeatCallError("seat_timeout")


async def seat_call(db: AsyncSession, *, person: User, device: UserDevice, folder: str, project_id: str | None,
                    system: str, user: str, model: str, engine: str, purpose: str, title: str = "Seat call",
                    timeout: float | None = None, sleep: Callable[[float], Awaitable[Any]] | None = None,
                    clock: Callable[[], float] = time.monotonic) -> SeatCallAnswer:
    if purpose not in SEAT_CALL_PURPOSES:
        raise ValueError(f"not a seat call purpose: {purpose}")
    thread = await open_thread(db, person_id=person.id, project_id=project_id,
                               metadata={PURPOSE_KEY: purpose, "title": title})
    job = await start_call(db, person_id=person.id, device=device, folder=folder, thread=thread,
                           prompt=SEAT_TURN_PROMPT, system=system, user=user, model=model, engine=engine)
    answered = await finish_call(db, job, thread, timeout=CALL_TIMEOUT_SECONDS if timeout is None else timeout,
                                 sleep=sleep or wait_a_moment, clock=clock, release=True)
    usage = dict(answered.get("usage") or {})
    return SeatCallAnswer(text=str(answered.get("text") or ""),
                          usage={key: int(usage.get(key) or 0) for key in ("input_tokens", "output_tokens")},
                          model=str(answered.get("model") or job.model or model)[:200])


__all__ = ["ANSWER_KEY", "CALL_TIMEOUT_SECONDS", "FLOW_GENERATION_PURPOSE", "POLL_SECONDS", "PURPOSE_KEY",
           "REQUEST_KEY", "REVIEW_PURPOSE", "SEAT_CALL_PURPOSES", "SeatCallAnswer", "SeatCallError",
           "choose_seat", "finish_call", "is_seat_call_thread", "open_thread", "person_seat", "seat_call",
           "start_call"]
