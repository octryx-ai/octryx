"""A finished task without a usable document is dropped, so no retry polls it and it holds no parser demand."""

from datetime import timedelta
from pathlib import Path

import httpx
import pytest
from sqlalchemy import select, text, update

from app.models.project.knowledge_evidence import KnowledgeProjectionOutboxEntry as Entry
from app.models.project.knowledge_evidence import KnowledgeSourceRevision
from app.models.project.knowledge_parsing import KnowledgeParseTask
from app.services.knowledge.ingestion import docling_client
from app.services.knowledge.projection.projector import EvidenceProjector
from app.time_utils import utc_now
from tests.services.knowledge.knowledge_parsed_documents_support import _document, _sandbox, _setup, _upload

DEMAND = Path(__file__).resolve().parents[4] / "deployment/helm/octryx/templates/_parse-demand.sql.tpl"
FAILED = {"status": "failure", "errors": ["internal detail"]}
COMPLETE = {"status": "success", "document": {"json_content": _document()}}


async def _demand(db) -> int:
    # The shipped view's own query; only the schema prefix and the UTC conversion are PostgreSQL syntax.
    query = DEMAND.read_text().split(" AS\n", 1)[1].split(";", 1)[0].replace("public.", "")
    postgres_now = "timezone('UTC', CURRENT_TIMESTAMP)"
    assert postgres_now in query
    return await db.scalar(text(query.replace(postgres_now, "CURRENT_TIMESTAMP")))


async def _due(db) -> None:
    await db.execute(update(Entry).values(next_attempt_at=utc_now() - timedelta(seconds=2)))
    await db.commit()


async def _start(db, results: list, *, version: str | None = None, attempts: int | None = None):
    submitted: list[str] = []

    def handler(request):
        path = request.url.path
        if path == "/version":
            return httpx.Response(200, json={"docling-serve": "1.35.0"})
        if path == "/v1/convert/file/async":
            submitted.append(f"task-{len(submitted) + 1}")
            return httpx.Response(200, json={"task_id": submitted[-1]})
        if path.startswith("/v1/status/poll/"):
            return httpx.Response(200, json={"task_status": "success"})
        assert path == f"/v1/result/{submitted[-1]}", "a dropped task is never read again"
        return httpx.Response(200, json=results.pop(0))

    workspace, user, runtime, _ = await _setup(db, _sandbox(handler))
    await _upload(db, runtime, workspace, user)
    if version:
        await db.execute(update(KnowledgeSourceRevision).values(parser_version=version))
    if attempts:
        await db.execute(update(Entry).values(max_attempts=attempts))
    await db.commit()
    projector = EvidenceProjector(runtime)

    async def step():
        await _due(db)
        return await projector.project_once(db, worker_id="parser")

    return step, submitted


async def _task(db) -> str | None:
    return await db.scalar(select(KnowledgeParseTask.task_ref))


@pytest.mark.parametrize("version", [None, "1.35.0+p1.do_ocr=false"], ids=["probe", "full"])
@pytest.mark.parametrize(("result", "failure"), [
    (FAILED, "parser_refused"),
    ({"status": "skipped"}, "parser_contract"),
    ({"status": "success", "document": {}}, "parser_contract"),
], ids=["failed", "unknown-status", "no-document"])
async def test_an_unusable_result_drops_its_task_and_its_demand(db, version, result, failure):
    step, submitted = await _start(db, [result], version=version)
    await step()
    assert await _task(db) == "task-1" and await _demand(db) == 1
    outcome = await step()
    assert outcome.outbox_state == "pending" and outcome.failure == failure
    assert await _task(db) is None
    assert await _demand(db) == 0, "nothing runs while the retry waits"
    await _due(db)
    assert await _demand(db) == 1
    await step()
    assert submitted == ["task-1", "task-2"] and await _task(db) == "task-2"


async def test_an_oversized_result_drops_its_task(db, monkeypatch):
    step, _ = await _start(db, [COMPLETE])
    await step()
    monkeypatch.setattr(docling_client, "MAX_RESULT_BYTES", 100)
    assert (await step()).failure == "parser_contract"
    assert await _task(db) is None and await _demand(db) == 0


async def test_repeated_conversion_failures_exhaust_the_budget_without_a_task(db):
    step, submitted = await _start(db, [FAILED, FAILED], attempts=2)
    states = [(await step()).outbox_state for _ in range(4)]
    assert states == ["pending", "pending", "pending", "dead_letter"]
    assert submitted == ["task-1", "task-2"]
    assert await _task(db) is None and await _demand(db) == 0


async def test_a_retry_after_a_failed_conversion_can_succeed(db):
    step, submitted = await _start(db, [FAILED, COMPLETE], version="1.35.0+p1.do_ocr=false")
    outcomes = [await step() for _ in range(4)]
    assert outcomes[-1].applied and outcomes[-1].spans_projected > 0
    assert submitted == ["task-1", "task-2"] and await _task(db) is None
