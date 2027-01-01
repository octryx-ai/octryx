"""The workflow workers must restart after a failed loop and preserve caller cancellation."""

import asyncio
from functools import partial

import pytest

from app.services.workflow_runs.review.runner import ReviewWorker
from app.services.workflow_runs.sweep import WorkflowRunSweepWorker
from app.services.workflow_runs.watch import WatchPollWorker

pytestmark = pytest.mark.asyncio


async def _nothing_to_purge(_db) -> int:
    return 0


@pytest.fixture(params=[partial(WorkflowRunSweepWorker, purge_transcripts=_nothing_to_purge), WatchPollWorker,
                        partial(ReviewWorker, proposal_steps=(_nothing_to_purge, _nothing_to_purge))], ids=["sweep", "watch", "review"])
def worker(request):
    return request.param(None)


async def test_worker_can_restart_after_stop_reports_a_failure(worker, monkeypatch):
    entered = asyncio.Event()

    async def failed():
        entered.set()
        raise RuntimeError("loop failed")

    monkeypatch.setattr(worker, "_run_loop", failed)
    await worker.start()
    await entered.wait()
    with pytest.raises(RuntimeError, match="loop failed"):
        await worker.stop()
    assert worker._task is None

    monkeypatch.setattr(worker, "_run_loop", asyncio.Event().wait)
    await worker.start()
    task = worker._task
    await worker.start()
    assert worker._task is task
    await worker.stop()
    await worker.stop()
    assert task.cancelled()


async def test_cancelling_the_caller_during_worker_shutdown_propagates(worker, monkeypatch):
    entered, cleaning = asyncio.Event(), asyncio.Event()

    async def loop():
        entered.set()
        try:
            await asyncio.Event().wait()
        finally:
            cleaning.set()
            await asyncio.Event().wait()

    monkeypatch.setattr(worker, "_run_loop", loop)
    await worker.start()
    await entered.wait()
    stopping = asyncio.create_task(worker.stop())
    await cleaning.wait()
    stopping.cancel()
    with pytest.raises(asyncio.CancelledError):
        await stopping
    assert worker._task is None
