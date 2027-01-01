from dataclasses import replace

from octryx_knowledge import Resolution

from app.models.project.knowledge_source_acl import KnowledgeSourceAcl
from app.services.knowledge.ingestion.spans import derive_evidence_key
from app.services.knowledge.ledger.citations import resolve_citations, resolve_reference
from app.services.knowledge.projection.projector import EvidenceProjector
from tests.knowledge_evidence_runtime_support import build_runtime
from tests.knowledge_evidence_seed_support import seed_workspace
from tests.support.knowledge_evidence_ledger_support import FIRST, SECOND, _authorized, _ingest


async def test_revision_bound_and_reauthorized(db):
    project = await seed_workspace(db)
    auth = await _authorized(db, project)
    runtime, _, _ = build_runtime()
    first = await _ingest(db, runtime, auth, FIRST)
    await EvidenceProjector(runtime).project_once(db, worker_id="sdk")
    key = derive_evidence_key(first.revision_id, 1)
    ref = (await resolve_citations(db, project, (key,)))[key].reference
    assert ref.source_id == first.source_id and ref.key == key
    assert set(ref.to_dict()) == {"source_id", "revision_id", "span_ordinal", "char_start", "char_end"}
    assert await resolve_reference(db, authorized=auth, reference=ref) == Resolution.CURRENT
    altered = replace(ref, char_end=ref.char_end + 1)
    assert await resolve_reference(db, authorized=auth, reference=altered) == Resolution.UNAVAILABLE
    acl = KnowledgeSourceAcl(project_id=project, source_key="runbook", restriction="restricted")
    db.add(acl)
    await db.commit()
    assert await resolve_reference(db, authorized=auth, reference=ref) == Resolution.UNAVAILABLE
    await db.delete(acl)
    await db.commit()
    await _ingest(db, runtime, auth, SECOND)
    await EvidenceProjector(runtime).project_once(db, worker_id="sdk")
    assert await resolve_reference(db, authorized=auth, reference=ref) == Resolution.UNAVAILABLE
