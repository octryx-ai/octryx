"""A partial conversion is served, stays visible, and can be parsed again without re-pointing an old citation."""

from __future__ import annotations

import dataclasses
from datetime import timedelta

import httpx
import pytest
from sqlalchemy import select, update

from app.models.project.knowledge_evidence import (
    OUTBOX_OPERATION_PARSE_REVISION,
    OUTBOX_OPERATION_PROJECT_REVISION,
    KnowledgeEvidenceSpan,
    KnowledgeSourceRevision,
)
from app.models.project.knowledge_evidence import KnowledgeProjectionOutboxEntry as Entry
from app.services.knowledge.embedding.catalog import embedding_space
from app.services.knowledge.embedding.port import EmbeddingRuntime
from app.services.knowledge.ingestion.docling_document import parse_document
from app.services.knowledge.ingestion.parser_port import (
    ConversionStatus,
    ParsedDocument,
    ParserError,
    ParserState,
    TaskStatus,
)
from app.services.knowledge.ledger.citations import resolve_citations
from app.services.knowledge.ledger.lifecycle import remove_source
from app.services.knowledge.projection.processing_status import StepStatus, revision_processing
from app.services.knowledge.projection.projector import EvidenceProjector
from app.services.knowledge.projection.recovery import recover_projection
from app.services.projection_recovery_vocabulary import (
    RECOVERY_OPERATION_REQUEUE,
    RECOVERY_OPERATION_REQUEUE_ON_REUPLOAD,
    RECOVERY_RESULT_ALREADY_PENDING,
    RECOVERY_RESULT_NOT_RECOVERABLE,
    RECOVERY_RESULT_REQUEUED,
)
from app.time_utils import utc_now
from tests.knowledge_evidence_text_support import ConceptEmbedder
from tests.services.knowledge.knowledge_parsed_documents_support import (
    FakeSandbox,
    _document,
    _sandbox,
    _setup,
    _upload,
)

LOCAL = embedding_space("local_mlminilm_384_v1")


def _partial_document() -> dict:
    # Everything from page 3 on is missing.
    document = _document()
    document["body"]["children"] = document["body"]["children"][:5]
    return document


PARTIAL = (_partial_document, ConversionStatus.PARTIAL)
COMPLETE = (_document, ConversionStatus.COMPLETE)


@dataclasses.dataclass
class ScriptedSandbox(FakeSandbox):
    results: list = dataclasses.field(default_factory=list)

    async def result(self, task_ref: str) -> ParsedDocument:
        document, conversion = self.results.pop(0)
        return ParsedDocument(document(), conversion)


@dataclasses.dataclass
class World:
    db: object
    runtime: object
    authorized: object
    user_id: str
    revision_id: str
    source_id: str

    async def due(self) -> None:
        await self.db.execute(update(Entry).values(next_attempt_at=utc_now() - timedelta(seconds=1)))
        await self.db.commit()

    async def step(self):
        await self.due()
        return await EvidenceProjector(self.runtime).project_once(self.db, worker_id="test")

    async def drain(self) -> None:
        for _ in range(30):
            if await self.step() is None:
                return
        raise AssertionError("the outbox did not drain")

    async def requeue(self, operation: str = RECOVERY_OPERATION_REQUEUE):
        return await recover_projection(
            self.db, authorized=self.authorized, revision_id=self.revision_id, operation=operation,
            actor_user_id=self.user_id,
        )

    async def spans(self) -> list[tuple[int, str, str]]:
        rows = await self.db.execute(
            select(KnowledgeEvidenceSpan.span_ordinal, KnowledgeEvidenceSpan.evidence_key, KnowledgeEvidenceSpan.text)
            .where(KnowledgeEvidenceSpan.revision_id == self.revision_id)
            .order_by(KnowledgeEvidenceSpan.span_ordinal)
        )
        return [tuple(row) for row in rows.all()]

    async def resolved(self, keys: tuple[str, ...]) -> dict:
        return await resolve_citations(self.db, self.authorized.project_id, keys)

    async def processing(self):
        return (await revision_processing(self.db, self.authorized.project_id, (self.revision_id,)))[self.revision_id]

    def index(self) -> dict[str, dict]:
        return self.runtime.runtime_client.workspace_records(self.authorized.workspace.canonical)


async def _partly_parsed(db, *, polls: list[TaskStatus], results: list) -> World:
    sandbox = ScriptedSandbox(polls=[TaskStatus.SUCCESS, *polls], results=[PARTIAL, *results])
    authorized, user_id, runtime, _ = await _setup(db, sandbox)
    runtime = dataclasses.replace(runtime, embedding=EmbeddingRuntime(space=LOCAL, embedder=ConceptEmbedder(LOCAL)))
    ingested = await _upload(db, runtime, authorized, user_id)
    # The OCR probe is covered elsewhere: start from the decided setting.
    await db.execute(update(KnowledgeSourceRevision).values(parser_version="1.35.0+p1.do_ocr=false"))
    await db.commit()
    world = World(db, runtime, authorized, user_id, ingested.revision_id, ingested.source_id)
    await world.drain()
    return world


@pytest.mark.parametrize(("state", "expected"), [
    ("success", ConversionStatus.COMPLETE), ("partial_success", ConversionStatus.PARTIAL),
])
async def test_the_adapter_types_the_conversion_status(state, expected):
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/version":
            return httpx.Response(200, json={"docling-serve": "1.35.0"})
        return httpx.Response(200, json={"status": state, "document": {"json_content": {"texts": []}}})

    assert await _sandbox(handler).result("task-1") == ParsedDocument({"texts": []}, expected)


def test_an_untyped_parser_result_is_a_contract_violation():
    with pytest.raises(ParserError) as raised:
        ParsedDocument({}, "partial")
    assert raised.value.state == ParserState.CONTRACT_VIOLATION


async def test_a_partial_parse_is_served_and_says_so(db):
    world = await _partly_parsed(db, polls=[], results=[])

    status = await world.processing()
    assert (status.parse, status.parse_failure, status.index) == (
        StepStatus.PARTIAL, "parser_partial", StepStatus.COMPLETE,
    )
    spans = await world.spans()
    served = await world.resolved(tuple(key for _, key, _ in spans))
    assert spans and len(served) == len(spans)
    assert all(citation.page_start in (1, 2) for citation in served.values())


async def test_a_complete_repeat_replaces_the_partial_spans(db):
    await check_complete_repeat(db)


async def check_complete_repeat(db):
    world = await _partly_parsed(db, polls=[TaskStatus.SUCCESS], results=[COMPLETE])
    before = await world.spans()
    old_keys = tuple(key for _, key, _ in before)

    assert (await world.requeue()).result == RECOVERY_RESULT_REQUEUED
    assert (await world.requeue()).result == RECOVERY_RESULT_ALREADY_PENDING
    assert (await world.processing()).parse is StepStatus.REPROCESSING
    assert len(await world.resolved(old_keys)) == len(old_keys), "served until the repeat succeeds"
    await world.drain()

    after = await world.spans()
    assert [text for *_, text in after] == [item.span.text for item in parse_document(_document())]
    assert after[0][0] == before[-1][0] + 1, "a removed passage's ordinal is never reused"
    assert await world.resolved(old_keys) == {}
    new_keys = tuple(key for _, key, _ in after)
    citations = await world.resolved(new_keys)
    assert {4, 5} <= {citation.page_start for citation in citations.values()}
    # The index holds exactly the served spans, each with a vector of its own text.
    assert sorted(world.index()) == sorted(new_keys)
    assert all(LOCAL.key in record.get("vectors", {}) for record in world.index().values())
    status = await world.processing()
    assert (status.parse, status.parse_failure, status.index) == (StepStatus.COMPLETE, None, StepStatus.COMPLETE)


async def test_a_repeat_that_is_partial_again_changes_nothing(db):
    world = await _partly_parsed(db, polls=[TaskStatus.SUCCESS], results=[PARTIAL])
    before = await world.spans()
    await world.requeue()
    await world.drain()
    assert await world.spans() == before
    assert (await world.processing()).parse is StepStatus.PARTIAL
    assert (await world.requeue()).result == RECOVERY_RESULT_REQUEUED, "it can be tried again"


async def test_a_failed_repeat_keeps_the_served_spans_and_shows_the_failure(db):
    world = await _partly_parsed(db, polls=[TaskStatus.FAILURE], results=[])
    before = await world.spans()
    await world.requeue()
    await world.step()  # submitted
    failed = await world.step()
    assert failed.failure == "parser_refused"
    assert len(await world.resolved(tuple(key for _, key, _ in before))) == len(before)
    status = await world.processing()
    assert (status.parse, status.parse_failure) == (StepStatus.REPROCESSING, "parser_refused")


async def test_a_repeat_whose_retries_are_spent_can_be_requeued(db):
    world = await _partly_parsed(db, polls=[TaskStatus.FAILURE], results=[])
    await world.requeue()
    await db.execute(
        update(Entry).where(Entry.operation == OUTBOX_OPERATION_PARSE_REVISION).values(max_attempts=1)
    )
    await db.commit()
    await world.step()
    assert (await world.step()).outbox_state == "dead_letter"
    assert (await world.processing()).parse is StepStatus.FAILED
    assert (await world.requeue()).result == RECOVERY_RESULT_REQUEUED


async def test_an_identical_reupload_does_not_start_a_repeat(db):
    world = await _partly_parsed(db, polls=[], results=[])
    refused = await world.requeue(RECOVERY_OPERATION_REQUEUE_ON_REUPLOAD)
    assert refused.result == RECOVERY_RESULT_NOT_RECOVERABLE
    assert (await world.processing()).parse is StepStatus.PARTIAL


async def test_a_late_repeat_does_not_bring_back_a_removed_source(db):
    world = await _partly_parsed(db, polls=[TaskStatus.SUCCESS], results=[COMPLETE])
    before = await world.spans()
    await world.requeue()
    await remove_source(db, authorized=world.authorized, source_id=world.source_id, actor_id=world.user_id)
    await world.drain()
    assert await world.spans() == before, "the ledger keeps its history"
    assert world.index() == {}
    assert await world.resolved(tuple(key for _, key, _ in before)) == {}


async def test_a_repeat_waits_for_a_running_projection(db):
    world = await _partly_parsed(db, polls=[TaskStatus.SUCCESS, TaskStatus.SUCCESS], results=[COMPLETE, COMPLETE])
    before = await world.spans()
    await world.requeue()
    await world.step()  # submitted
    project = Entry.operation == OUTBOX_OPERATION_PROJECT_REVISION
    await db.execute(
        update(Entry).where(project).values(state="claimed", claimed_until=utc_now() + timedelta(minutes=5))
    )
    await db.commit()

    waiting = await world.step()
    assert waiting.deferred and waiting.failure is None
    assert await world.spans() == before

    await db.execute(update(Entry).where(project).values(state="applied", claimed_until=None))
    await db.commit()
    await world.drain()
    assert len(await world.spans()) == len(parse_document(_document()))


async def test_dead_letter_projection_cannot_poll_the_same_completed_parse_forever(db):
    from app.services.knowledge.projection.span_replacement import remove_replaced_spans

    world = await _partly_parsed(db, polls=[], results=[])
    before = await world.spans()
    await db.execute(update(Entry).where(
        Entry.operation == OUTBOX_OPERATION_PROJECT_REVISION, Entry.revision_id == world.revision_id
    ).values(state="dead_letter"))
    await db.commit()
    with pytest.raises(ParserError) as caught:
        await remove_replaced_spans(db, world.authorized.project_id, world.revision_id)
    assert caught.value.reason == "projection_requires_recovery"
    assert await world.spans() == before
