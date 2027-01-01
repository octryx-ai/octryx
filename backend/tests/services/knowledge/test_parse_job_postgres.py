"""Two independent database connections observe the same due parser job."""

import asyncio

from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.models.project.knowledge_evidence import PROJECTION_FAILURE_UNAVAILABLE, KnowledgeProjectionOutboxEntry
from app.services.knowledge.projection import outbox
from tests.alembic_model_parity_support import migrated_database, requires_postgres
from tests.services.knowledge.knowledge_parsed_documents_support import FakeSandbox, _setup, _upload

pytestmark = requires_postgres


async def _race(url, monkeypatch):
    engine = create_async_engine(url)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    candidate_read = asyncio.Event()
    released = asyncio.Event()
    claim = outbox._claim

    async def pause(db, row, **kwargs):
        if kwargs["worker_id"] == "late":
            candidate_read.set()
            await released.wait()
        return await claim(db, row, **kwargs)

    monkeypatch.setattr(outbox, "_claim", pause)
    monkeypatch.setenv("OCTRYX_PROJECTION_ROLE", "parse")
    try:
        async with factory() as first, factory() as second, asyncio.TaskGroup() as tasks:
            workspace, user, runtime, _ = await _setup(first, FakeSandbox(polls=[]))
            await _upload(first, runtime, workspace, user)
            await first.commit()
            late = tasks.create_task(outbox.claim_next(second, worker_id="late"))
            await asyncio.wait_for(candidate_read.wait(), 10)
            winner = await outbox.claim_next(first, worker_id="first")
            assert winner is not None
            assert await outbox.mark_failed(first, winner, PROJECTION_FAILURE_UNAVAILABLE) == "pending"
            released.set()
            assert await late is None
            row = await first.scalar(select(KnowledgeProjectionOutboxEntry).execution_options(populate_existing=True))
            assert row.state == "pending" and row.attempt_count == 1
    finally:
        await engine.dispose()


def test_a_competing_parser_cannot_skip_the_backoff(tmp_path, monkeypatch):
    with migrated_database("postgresql", tmp_path) as database:
        asyncio.run(_race(database.url, monkeypatch))


async def _repeat(url):
    from tests.services.knowledge.test_partial_parse_reprocessing import check_complete_repeat

    engine = create_async_engine(url)
    try:
        async with async_sessionmaker(engine, expire_on_commit=False)() as db:
            await check_complete_repeat(db)
    finally:
        await engine.dispose()


def test_partial_replacement_preserves_citation_identity_on_postgres(tmp_path):
    with migrated_database("postgresql", tmp_path) as database:
        asyncio.run(_repeat(database.url))


async def _replace_extracted(url):
    from sqlalchemy import text

    from app.models.project.knowledge_evidence import OUTBOX_OPERATION_EXTRACT_GRAPH
    from app.models.project.knowledge_temporal import KnowledgeGraphEpisode
    from app.services.knowledge.ingestion.parser_port import TaskStatus
    from app.services.knowledge.ledger.obligations import ensure_graph_extraction
    from app.services.knowledge.temporal.replacement import extraction_idle
    from tests.services.knowledge.test_knowledge_temporal_graph_postgres import _seed_graph
    from tests.services.knowledge.test_partial_parse_reprocessing import COMPLETE, _partly_parsed

    engine = create_async_engine(url)
    try:
        async with async_sessionmaker(engine, expire_on_commit=False)() as db:
            world = await _partly_parsed(db, polls=[TaskStatus.SUCCESS], results=[COMPLETE])
            project, revision = world.authorized.project_id, world.revision_id
            await _seed_graph(db, project)
            await db.execute(text("UPDATE kg_edge SET episodes = ARRAY['ep1','ep2'] WHERE uuid = 'e-java'"))
            db.add(KnowledgeGraphEpisode(
                episode_uuid="ep1", project_id=project, revision_id=revision, span_ordinal=1,
                group_id="boot", extraction_profile="example",
            ))
            await ensure_graph_extraction(db, project, revision)
            await db.flush()
            assert not await extraction_idle(db, project, revision)
            entry = KnowledgeProjectionOutboxEntry
            job = await db.scalar(select(entry).where(entry.operation == OUTBOX_OPERATION_EXTRACT_GRAPH))
            job.state = "applied"
            await db.commit()
            await world.requeue()
            for _ in range(12):
                await world.step()
                await db.refresh(job)
                if job.state == "pending":
                    break
            assert job.state == "pending" and job.projected_through_ordinal == 0
            assert await db.get(KnowledgeGraphEpisode, "ep1") is None
            assert await db.scalar(text("SELECT episodes FROM kg_edge WHERE uuid = 'e-java'")) == ["ep2"]
            assert not await db.scalar(text("SELECT count(*) FROM kg_edge WHERE 'ep1' = ANY(episodes)"))
    finally:
        await engine.dispose()


def test_reparse_only_restarts_previously_requested_extraction(tmp_path):
    with migrated_database("postgresql", tmp_path) as database:
        asyncio.run(_replace_extracted(database.url))
