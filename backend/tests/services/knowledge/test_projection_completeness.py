"""Projecting a revision is repeatable, complete before it is current, and safe against late jobs."""

from __future__ import annotations

from datetime import timedelta
from unittest.mock import patch

from sqlalchemy import select, update

from app.models.project.knowledge_evidence import (
    OUTBOX_OPERATION_RETIRE_REVISION,
    KnowledgeEvidenceSpan,
    KnowledgeSourceRevision,
)
from app.models.project.knowledge_evidence import KnowledgeProjectionOutboxEntry as Entry
from app.services.knowledge.access.authorization import authorize_workspace
from app.services.knowledge.evidence_index.errors import EvidenceIndexUnavailableError
from app.services.knowledge.evidence_index.operations import UPSERT_EVIDENCE_SCOPED
from app.services.knowledge.ingestion.text_ingest import ingest_text_source
from app.services.knowledge.projection import projector as projector_module
from app.services.knowledge.projection.projector import EvidenceProjector
from app.services.knowledge.retrieval.evidence import retrieve_workspace_evidence
from app.time_utils import utc_now
from tests.knowledge_evidence_runtime_support import build_runtime
from tests.knowledge_evidence_seed_support import fetch_user, seed_member, seed_workspace

V1 = b"The failover drill runs every Monday.\n"
V2 = b"The failover drill runs every second Tuesday.\n"


async def _world(db):
    workspace_id = await seed_workspace(db)
    user_id = await seed_member(db, workspace_id=workspace_id, role="admin")
    authorized = await authorize_workspace(db, current_user=await fetch_user(db, user_id), workspace_id=workspace_id)
    runtime, _, index = build_runtime()

    async def upload(data: bytes):
        return await ingest_text_source(
            db, runtime=runtime, authorized=authorized, source_key="drill", display_title="Drill plan",
            declared_media_type="text/markdown", data=data, created_by=user_id,
        )

    return authorized, runtime, index, upload


async def _schedule(db, delay: timedelta, *conditions) -> None:
    await db.execute(update(Entry).where(*conditions).values(next_attempt_at=utc_now() + delay))
    await db.commit()


async def _drain(db, runtime) -> None:
    for _ in range(20):
        if await EvidenceProjector(runtime).project_once(db, worker_id="test") is None:
            return
    raise AssertionError("the outbox did not drain")


async def _served(db, runtime, authorized) -> list[str]:
    found = await retrieve_workspace_evidence(db, runtime=runtime, authorized=authorized, query_text="drill")
    return [item.text for item in found.evidence]


async def test_an_interrupted_projection_resumes_without_duplicates(db):
    authorized, runtime, index, upload = await _world(db)
    ingested = await upload("\n\n".join(f"Drill step number {n}." for n in range(7)).encode())
    projector = EvidenceProjector(runtime)
    upserts = 0

    def interrupt(key: str, _parameters: dict):
        nonlocal upserts
        if key == UPSERT_EVIDENCE_SCOPED:
            upserts += 1
            if upserts == 5:
                raise EvidenceIndexUnavailableError()
        return None

    index.intercept = interrupt
    with patch.object(projector_module, "MAX_SPANS_PER_RUN", 3):
        assert (await projector.project_once(db, worker_id="first")).spans_projected == 3
        assert (await projector.project_once(db, worker_id="first")).failure == "unavailable"
        assert await db.scalar(select(Entry.projected_through_ordinal)) == 3
        assert len(await _served(db, runtime, authorized)) == 0, "a partly projected revision is not served"
        await _schedule(db, timedelta(seconds=-1))
        await _drain(db, runtime)

    keys = (
        await db.execute(
            select(KnowledgeEvidenceSpan.evidence_key).where(KnowledgeEvidenceSpan.revision_id == ingested.revision_id)
        )
    ).scalars().all()
    assert index.evidence_keys(authorized.workspace.canonical) == tuple(sorted(keys))
    served = await _served(db, runtime, authorized)
    assert len(served) == len(set(served)) == 7


async def test_an_incomplete_revision_does_not_replace_the_served_one(db):
    authorized, runtime, _, upload = await _world(db)
    await upload(V1)
    await _drain(db, runtime)
    second = await upload(V2)
    await db.execute(
        update(KnowledgeSourceRevision).where(KnowledgeSourceRevision.id == second.revision_id).values(span_count=2)
    )
    await db.commit()

    outcome = await EvidenceProjector(runtime).project_once(db, worker_id="test")

    assert outcome.failure == "ledger_inconsistent" and not outcome.applied
    assert await _served(db, runtime, authorized) == [V1.decode().strip()]


async def test_a_late_retirement_does_not_empty_a_revision_that_is_current_again(db):
    authorized, runtime, index, upload = await _world(db)
    first = await upload(V1)
    await _drain(db, runtime)
    await upload(V2)
    await EvidenceProjector(runtime).project_once(db, worker_id="test")
    late = (Entry.revision_id == first.revision_id, Entry.operation == OUTBOX_OPERATION_RETIRE_REVISION)
    assert await db.scalar(select(Entry.state).where(*late)) == "pending"
    await _schedule(db, timedelta(hours=1), *late)

    await upload(V1)
    await _drain(db, runtime)
    assert await _served(db, runtime, authorized) == [V1.decode().strip()]
    keys = index.evidence_keys(authorized.workspace.canonical)

    await _schedule(db, timedelta(seconds=-1), *late)
    outcome = await EvidenceProjector(runtime).project_once(db, worker_id="late")

    assert outcome.applied and outcome.spans_projected == 0
    assert index.evidence_keys(authorized.workspace.canonical) == keys
    assert await _served(db, runtime, authorized) == [V1.decode().strip()]
