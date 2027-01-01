"""Job news for open chats, published in order once the caller's transaction is committed (``devices.jobs_channel``)."""

from __future__ import annotations

import asyncio
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ...after_commit import schedule_after_commit
from ...models import DeviceJob
from ..device_contracts.jobs import EVENT_TYPE
from ..session_contracts.live_stream import session_stream_manager
from .job_state import serialize_job

_publishing: set[asyncio.Task] = set()  # the loop itself keeps only weak references to its tasks


class JobNotices:
    # Open it before the work it reports: a follow-up turn that work offers is then published after its notice.

    def __init__(self, db: AsyncSession) -> None:
        self._db = db
        self._items: list[tuple[str, dict[str, Any]]] = []
        self._schedule()

    def _schedule(self) -> None:
        schedule_after_commit(self._db, self._deliver, "job_notices")

    def add(self, job: DeviceJob, payload: dict[str, Any], *, device_name: str = "") -> None:
        # Read now: the row may change or expire before the commit.
        self._items.append((job.session_id, {"job": serialize_job(job, device_name=device_name), **payload}))
        self._schedule()  # keeps its place; needed again only when the work committed in between

    def _deliver(self, _key: str) -> None:
        items, self._items = self._items, []
        if not items:
            return
        task = asyncio.get_running_loop().create_task(_publish(items))
        _publishing.add(task)
        task.add_done_callback(_publishing.discard)


async def _publish(items: list[tuple[str, dict[str, Any]]]) -> None:
    for session_id, payload in items:
        await session_stream_manager.publish(session_id, EVENT_TYPE, payload)


__all__ = ["EVENT_TYPE", "JobNotices"]
