"""Parallel local reranks wait briefly for the single CPU worker instead of failing, within fixed bounds."""

from __future__ import annotations

import asyncio
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from threading import BoundedSemaphore, Event, Lock

import pytest

from app.services.knowledge.embedding.port import EmbeddingError, EmbeddingState
from app.services.knowledge.rerank import local
from app.services.knowledge.rerank.catalog import reranker_spec

SLOTS = 2


class Inference:

    def __init__(self) -> None:
        self.gate = Event()
        self.queries: list[str] = []
        self.active = 0
        self.peak = 0
        self._lock = Lock()

    def __call__(self, _tokenizer, _session, query, documents):
        with self._lock:
            self.queries.append(query)
            self.active += 1
            self.peak = max(self.peak, self.active)
        try:
            assert self.gate.wait(timeout=10), "the test never opened the gate"
            return [0.5] * len(documents)
        finally:
            with self._lock:
                self.active -= 1


@pytest.fixture
def inference(monkeypatch):
    fake = Inference()
    worker = ThreadPoolExecutor(max_workers=1)
    monkeypatch.setattr(local, "_WORKER", worker)
    monkeypatch.setattr(local, "_SLOTS", BoundedSemaphore(SLOTS))
    monkeypatch.setattr(local, "_WAITING", deque())
    monkeypatch.setattr(local, "_load", lambda _path: (None, None))
    monkeypatch.setattr(local, "_batch", fake)
    yield fake
    fake.gate.set()
    worker.shutdown(wait=True)


@pytest.fixture
def scorer(inference, tmp_path):
    return local.LocalReranker(reranker_spec("local_minilm_v2"), tmp_path)


def _free_slots() -> int:
    taken = 0
    while local._SLOTS.acquire(blocking=False):
        taken += 1
    for _ in range(taken):
        local._SLOTS.release()
    return taken


async def _until(condition) -> None:
    async with asyncio.timeout(5):
        while not condition():
            await asyncio.sleep(0.005)


async def _occupy(scorer, inference) -> list[asyncio.Task]:
    running = asyncio.create_task(scorer.rerank("running", ["text"]))
    await _until(lambda: inference.queries == ["running"])
    queued = asyncio.create_task(scorer.rerank("queued", ["text"]))
    await _until(lambda: _free_slots() == 0)
    return [running, queued]


async def _cancel(task: asyncio.Task) -> None:
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task


async def test_parallel_clients_all_succeed_in_arrival_order_on_one_worker(scorer, inference):
    tasks = await _occupy(scorer, inference)
    for number in range(4):
        tasks.append(asyncio.create_task(scorer.rerank(f"waiting-{number}", ["text"])))
        await _until(lambda expected=number + 1: len(local._WAITING) == expected)
    inference.gate.set()

    results = await asyncio.gather(*tasks)

    assert [len(scores) for scores in results] == [1] * 6
    assert inference.queries == ["running", "queued", *(f"waiting-{number}" for number in range(4))]
    assert inference.peak == 1
    assert not local._WAITING and _free_slots() == SLOTS


async def test_a_full_waiting_line_refuses_at_once(monkeypatch, scorer, inference):
    monkeypatch.setattr(local, "MAX_WAITING", 1)
    monkeypatch.setattr(local, "SLOT_WAIT_SECONDS", 60.0)
    tasks = await _occupy(scorer, inference)
    tasks.append(asyncio.create_task(scorer.rerank("waiting", ["text"])))
    await _until(lambda: len(local._WAITING) == 1)

    async with asyncio.timeout(5):
        with pytest.raises(EmbeddingError) as refused:
            await scorer.rerank("refused", ["text"])

    assert refused.value.state == EmbeddingState.LIMIT_EXCEEDED and refused.value.reason == "reranker_busy"
    inference.gate.set()
    await asyncio.gather(*tasks)
    assert "refused" not in inference.queries
    assert not local._WAITING and _free_slots() == SLOTS


async def test_the_wait_is_bounded_and_leaves_nothing_behind(monkeypatch, scorer, inference):
    monkeypatch.setattr(local, "SLOT_WAIT_SECONDS", 0.05)
    tasks = await _occupy(scorer, inference)

    async with asyncio.timeout(5):
        with pytest.raises(EmbeddingError) as refused:
            await scorer.rerank("late", ["text"])

    assert refused.value.state == EmbeddingState.LIMIT_EXCEEDED and refused.value.reason == "reranker_busy"
    assert not local._WAITING
    inference.gate.set()
    await asyncio.gather(*tasks)
    assert "late" not in inference.queries and _free_slots() == SLOTS


async def test_a_cancelled_waiter_gives_its_place_to_the_next(scorer, inference):
    tasks = await _occupy(scorer, inference)
    first = asyncio.create_task(scorer.rerank("first", ["text"]))
    await _until(lambda: len(local._WAITING) == 1)
    tasks.append(asyncio.create_task(scorer.rerank("second", ["text"])))
    await _until(lambda: len(local._WAITING) == 2)

    await _cancel(first)

    assert len(local._WAITING) == 1
    inference.gate.set()
    await asyncio.gather(*tasks)
    assert inference.queries == ["running", "queued", "second"]
    assert not local._WAITING and _free_slots() == SLOTS


async def test_a_caller_timeout_ends_the_wait(scorer, inference):
    tasks = await _occupy(scorer, inference)
    with pytest.raises(TimeoutError):
        async with asyncio.timeout(0.05):
            await scorer.rerank("timed-out", ["text"])
    assert not local._WAITING
    inference.gate.set()
    await asyncio.gather(*tasks)
    assert "timed-out" not in inference.queries and _free_slots() == SLOTS


async def test_a_cancelled_running_request_keeps_its_slot_and_stops_at_the_next_batch(scorer, inference):
    task = asyncio.create_task(scorer.rerank("running", ["text"] * (local.BATCH_SIZE * 3)))
    await _until(lambda: inference.active == 1)

    await _cancel(task)

    assert _free_slots() == SLOTS - 1, "the worker is still busy"
    inference.gate.set()
    await _until(lambda: _free_slots() == SLOTS)
    assert inference.queries == ["running"], "the remaining batches are skipped"


async def test_a_cancelled_queued_request_keeps_its_slot_until_the_worker_drops_it(scorer, inference):
    running, queued = await _occupy(scorer, inference)

    await _cancel(queued)

    assert _free_slots() == 0, "the job is still in the executor queue, so it still counts"
    inference.gate.set()
    await running
    await _until(lambda: _free_slots() == SLOTS)
    assert inference.queries == ["running"]


async def test_cold_burst_is_admitted_before_any_inference_completes(scorer, inference, monkeypatch):
    monkeypatch.setattr(local, "_SLOTS", BoundedSemaphore(local.MAX_SUBMITTED))
    monkeypatch.setattr(local, "SLOT_WAIT_SECONDS", 0)
    tasks = [asyncio.create_task(scorer.rerank(f"request-{i}", ["text"])) for i in range(3)]
    await _until(lambda: inference.queries == ["request-0"])
    assert all(not task.done() for task in tasks)
    inference.gate.set()
    assert all(len(result) == 1 for result in await asyncio.gather(*tasks))
    assert inference.peak == 1 and _free_slots() == local.MAX_SUBMITTED
