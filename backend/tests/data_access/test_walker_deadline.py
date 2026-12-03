"""The walker's wait: a hanging request fails after the stall, a busy one is waited for, the slowest is kept."""

from __future__ import annotations

import asyncio
import time

import pytest

from tests.data_access import walker_deadline
from tests.data_access.walker_deadline import Slowest, StalledError, until_answered


@pytest.fixture
def quick(monkeypatch):
    monkeypatch.setattr(walker_deadline, "STALL_SECONDS", 0.3)
    monkeypatch.setattr(walker_deadline, "POLL_SECONDS", 0.05)
    monkeypatch.setattr(walker_deadline, "CPU_PER_POLL_SECONDS", 0.005)
    monkeypatch.setattr(walker_deadline, "SLOWEST", Slowest())


async def test_a_request_that_waits_without_working_fails_as_stalled(quick):
    cancelled = asyncio.Event()

    async def hangs():
        try:
            await asyncio.sleep(60)
        finally:
            cancelled.set()

    with pytest.raises(StalledError, match="no progress"):
        await until_answered(hangs(), "/hangs", None)
    await asyncio.wait_for(cancelled.wait(), 1)


async def test_a_request_that_keeps_working_past_the_stall_is_answered(quick):
    async def busy():
        until = time.monotonic() + 0.8
        while time.monotonic() < until:
            sum(range(20_000))
            await asyncio.sleep(0)
        return "answer"

    assert await until_answered(busy(), "/busy", "admin") == "answer"
    assert walker_deadline.SLOWEST.path == "/busy" and walker_deadline.SLOWEST.seconds >= 0.8


async def test_the_ceiling_fails_a_request_that_works_forever(quick, monkeypatch):
    monkeypatch.setattr(walker_deadline, "CEILING_SECONDS", 0.4)

    async def spins():
        while True:
            sum(range(20_000))
            await asyncio.sleep(0)

    with pytest.raises(StalledError, match="no answer in 0.4s"):
        await until_answered(spins(), "/spins", None)


def test_the_slowest_answer_is_kept_with_its_caller():
    slowest = Slowest()
    slowest.note(1.5, "/a", "admin")
    slowest.note(0.5, "/b", None)
    slowest.note(2.25, "/c", None)
    assert str(slowest) == "/c as anonymous: 2.25s"
