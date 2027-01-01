"""The isolated parse worker claims nothing until the schema matches its code."""

import asyncio
import os
import signal
from contextlib import asynccontextmanager
from types import SimpleNamespace

import pytest

from app import parse_worker_main as worker


@pytest.fixture
def events(monkeypatch):
    log: list[str] = []
    answers = [False, False, True]

    @asynccontextmanager
    async def schema(_engine):
        ready = answers.pop(0)
        log.append(f"schema:{ready}")
        yield ready
        log.append("released")

    class Projector:
        def __init__(self, _runtime):
            pass

        async def project_once(self, _db, *, worker_id):
            log.append("claim")
            os.kill(os.getpid(), signal.SIGTERM)

    async def connect(_path):
        async def closed():
            return None

        return None, SimpleNamespace(close=lambda: None, wait_closed=closed)

    @asynccontextmanager
    async def session():
        yield None

    monkeypatch.setenv("OCTRYX_PROJECTION_ROLE", "parse")
    monkeypatch.setenv("OCTRYX_KNOWLEDGE_PARSER_SOCKET", "/unused.sock")
    monkeypatch.setattr(worker, "get_evidence_runtime", lambda: SimpleNamespace(parser=object()))
    monkeypatch.setattr(worker, "EvidenceProjector", Projector)
    monkeypatch.setattr(worker, "async_session_factory", session)
    monkeypatch.setattr(worker, "hold_ready_schema", schema)
    monkeypatch.setattr(worker, "IDLE_SECONDS", 0.01)
    monkeypatch.setattr(worker.asyncio, "open_unix_connection", connect)
    return log


async def test_no_job_is_claimed_before_the_schema_is_ready(events):
    await asyncio.wait_for(worker.main(), 10)
    waiting = ["schema:False", "released"]
    assert events == [*waiting, *waiting, "schema:True", "claim", "released"], "the schema is held during the job"


async def test_the_init_step_returns_once_ready_without_claiming(events):
    await asyncio.wait_for(worker.main(["--wait-for-schema"]), 10)
    assert events[-2:] == ["schema:True", "released"] and "claim" not in events


async def test_an_interrupted_init_step_does_not_report_success(events, monkeypatch):
    @asynccontextmanager
    async def never(_engine):
        os.kill(os.getpid(), signal.SIGTERM)
        yield False

    monkeypatch.setattr(worker, "hold_ready_schema", never)
    with pytest.raises(SystemExit) as stopped:
        await asyncio.wait_for(worker.main(["--wait-for-schema"]), 10)
    assert stopped.value.code == 1
