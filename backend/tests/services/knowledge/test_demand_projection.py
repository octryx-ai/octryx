from sqlalchemy import update

from app.models.project.knowledge_evidence import OUTBOX_OPERATION_PARSE_REVISION, KnowledgeProjectionOutboxEntry
from app.services.knowledge.projection.outbox import claim_next
from tests.services.knowledge.knowledge_evidence_projection_support import _prepared


async def test_parse_only_and_api_workers_claim_disjoint_operations(db, monkeypatch):
    _, _, _, _, first = await _prepared(db)
    _, _, _, _, second = await _prepared(db)
    await db.execute(update(KnowledgeProjectionOutboxEntry).where(
        KnowledgeProjectionOutboxEntry.revision_id == first.revision_id
    ).values(operation=OUTBOX_OPERATION_PARSE_REVISION))
    await db.commit()
    monkeypatch.setenv("OCTRYX_PROJECTION_ROLE", "index")
    assert (await claim_next(db, worker_id="api")).revision_id == second.revision_id
    assert await claim_next(db, worker_id="api") is None
    monkeypatch.setenv("OCTRYX_PROJECTION_ROLE", "parse")
    assert (await claim_next(db, worker_id="parser")).revision_id == first.revision_id
    assert await claim_next(db, worker_id="parser") is None
