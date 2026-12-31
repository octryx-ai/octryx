"""A vanished result can be retried without duplicating a task on an ambiguous transport failure."""

from __future__ import annotations

import httpx
import pytest
from sqlalchemy import select, update

from app.models.project.knowledge_evidence import KnowledgeProjectionOutboxEntry as Entry
from app.models.project.knowledge_parsing import KnowledgeParseTask
from app.services.knowledge.ingestion.docling_client import MAX_SMALL_RESPONSE_BYTES
from app.services.knowledge.ingestion.parser_port import ParserError, ParserState, TaskStatus
from app.services.knowledge.projection.projector import EvidenceProjector
from app.time_utils import utc_now
from tests.services.knowledge.knowledge_parsed_documents_support import PDF, _sandbox, _setup, _upload


def _version():
    return httpx.Response(200, json={"docling-serve": "1.35.0"})


@pytest.mark.parametrize("status", [404, 410, 408, 429, 503, "timeout"])
async def test_result_recovery_discards_only_a_confirmed_lost_task(db, status):
    submitted = []
    polled = []

    def handler(request):
        path = request.url.path
        if path == "/version":
            return _version()
        if path == "/v1/convert/file/async":
            submitted.append(path)
            return httpx.Response(200, json={"task_id": f"task-{len(submitted)}"})
        if path.startswith("/v1/status/poll/"):
            polled.append(path)
            return httpx.Response(200, json={"task_status": "success"})
        assert path == "/v1/result/task-1"
        if status == "timeout":
            raise httpx.ReadTimeout("internal detail")
        return httpx.Response(status, json={"detail": "internal detail"})

    workspace, user, runtime, _ = await _setup(db, _sandbox(handler))
    await _upload(db, runtime, workspace, user)
    projector = EvidenceProjector(runtime)
    await projector.project_once(db, worker_id="first")
    await db.execute(update(Entry).values(next_attempt_at=utc_now()))
    await db.commit()
    outcome = await projector.project_once(db, worker_id="second")
    assert outcome.failure == "parser_unavailable"
    lost = status in (404, 410)
    assert await db.scalar(select(KnowledgeParseTask.task_ref)) == (None if lost else "task-1")
    assert await db.scalar(select(Entry.attempt_count)) == 1
    assert await projector.project_once(db, worker_id="early") is None
    await db.execute(update(Entry).values(next_attempt_at=utc_now()))
    await db.commit()
    await projector.project_once(db, worker_id="third")
    assert (len(submitted), len(polled)) == ((2, 1) if lost else (1, 2))


@pytest.mark.parametrize("action", ["poll", "result"])
async def test_a_restarted_unpinned_sandbox_must_not_supply_a_result(action):
    calls = []

    def handler(request):
        calls.append(request.url.path)
        if request.url.path == "/version":
            return httpx.Response(200, json={"docling-serve": "1.36.0"})
        return httpx.Response(200, json={"task_status": "success", "status": "success",
                                         "document": {"json_content": {}}})

    with pytest.raises(ParserError, match="version_mismatch"):
        await getattr(_sandbox(handler), action)("task-1")
    assert calls == ["/version"]


@pytest.mark.parametrize("status", [404, 410])
async def test_a_missing_poll_reference_is_lost(status):
    def handler(request):
        return _version() if request.url.path == "/version" else httpx.Response(status)

    assert await _sandbox(handler).poll("task-1") == TaskStatus.LOST


async def test_submission_stops_reading_an_oversized_reply():
    class Oversized(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield b"x" * (MAX_SMALL_RESPONSE_BYTES + 1)
            pytest.fail("the adapter buffered the rest of an oversized response")

    def handler(request):
        return _version() if request.url.path == "/version" else httpx.Response(200, stream=Oversized())

    with pytest.raises(ParserError, match="response_too_large"):
        await _sandbox(handler).submit(PDF, "application/pdf")


@pytest.mark.parametrize("body", [{"status": []}, {"status": {}}, {"status": "unexpected"}, {}])
async def test_an_unrecognized_result_state_is_a_contract_error(body):
    def handler(request):
        return _version() if request.url.path == "/version" else httpx.Response(200, json=body)

    with pytest.raises(ParserError) as caught:
        await _sandbox(handler).result("task-1")
    assert caught.value.state == ParserState.CONTRACT_VIOLATION


@pytest.mark.parametrize("page_range", [(), (1,), (1, 2, 3), "12", (True, 2)])
async def test_invalid_page_ranges_are_rejected_before_submission(page_range):
    parser = _sandbox(lambda request: pytest.fail("no request expected"))
    with pytest.raises(ParserError, match="submission"):
        await parser.submit(PDF, "application/pdf", page_range=page_range)
