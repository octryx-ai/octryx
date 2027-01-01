"""Lifecycle shared by the workflow background loops."""

from __future__ import annotations

import asyncio
from abc import ABC, abstractmethod


class WorkflowWorker(ABC):
    def __init__(self, session_factory, *, interval_seconds: int) -> None:
        self._session_factory = session_factory
        self._interval_seconds = interval_seconds
        self._task: asyncio.Task[None] | None = None

    async def start(self) -> None:
        if self._task is None:
            self._task = asyncio.create_task(self._run_loop())

    async def stop(self) -> None:
        task = self._task
        if task is None:
            return
        task.cancel()
        try:
            # Only the loop's cancellation is expected. Cancellation of the caller must propagate.
            await asyncio.gather(task, return_exceptions=True)
            if not task.cancelled():
                task.result()
        finally:
            if self._task is task and task.done():
                self._task = None

    @abstractmethod
    async def _run_loop(self) -> None: ...
