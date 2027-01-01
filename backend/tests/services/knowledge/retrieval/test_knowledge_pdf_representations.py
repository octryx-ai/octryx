"""One PDF held twice (Docling and PyMuPDF): search serves the Docling representation, direct reads keep both."""

from __future__ import annotations

import hashlib

import pytest

from app.models.project.knowledge_evidence import (
    OUTBOX_OPERATION_PARSE_REVISION,
    OUTBOX_STATE_APPLIED,
    PROJECTION_FAILURE_PARSER_PARTIAL,
    REVISION_STATE_SUPERSEDED,
    KnowledgeProjectionOutboxEntry,
    KnowledgeRevisionScope,
    KnowledgeSourceRevision,
    KnowledgeWorkspaceVectorSpace,
)
from app.models.project.knowledge_source_acl import KnowledgeWorkspaceAclMarker
from app.services.knowledge.access.authorization import authorize_workspace
from app.services.knowledge.access.source_acl import restrict_source
from app.services.knowledge.embedding.catalog import embedding_space
from app.services.knowledge.embedding.port import EmbeddingPurpose, EmbeddingRuntime
from app.services.knowledge.evidence_index.operations import COUNT_REVISION_VECTORS
from app.services.knowledge.ingestion.docling_client import PARSER_NAME
from app.services.knowledge.ingestion.spans import derive_evidence_key
from app.services.knowledge.ledger.reading import read_span_window
from app.services.knowledge.projection.acl_marker import ACL_MARKER_VERSION
from app.services.knowledge.retrieval.evidence import LEXICAL_MODES, VECTOR_MODES, retrieve_workspace_evidence
from app.services.knowledge.retrieval.hybrid import hybrid_workspace_evidence
from app.services.knowledge.retrieval.representations import SUPERSEDED_PARSER
from app.services.mcp_governed_caller import McpCaller
from app.services.mcp_governed_dispatch import run_governed_mcp_tool
from tests.knowledge_evidence_runtime_support import build_runtime
from tests.knowledge_evidence_seed_support import fetch_user, seed_member, seed_workspace
from tests.knowledge_evidence_text_support import ConceptEmbedder
from tests.knowledge_runtime_support import set_evidence_runtime
from tests.services.knowledge.structured.structured_graph_support import seed_parsed_revision, span

SPACE = embedding_space("local_mlminilm_384_v1")
DIGEST = hashlib.sha256(b"sample pdf").hexdigest()
QUERY = "failover drill"


class _World:
    def __init__(self, db, authorized, user_id: str) -> None:
        self.db, self.authorized, self.user_id = db, authorized, user_id
        self.embedder = ConceptEmbedder(SPACE)
        self.runtime, _, self.index = build_runtime(embedding=EmbeddingRuntime(space=SPACE, embedder=self.embedder))

    async def add(self, parser: str, *, copies: int = 1, digest: str = DIGEST, products=(), restricted=False, suffix="") -> str:
        project_id, texts = self.authorized.project_id, [f"The failover drill, part {n}." for n in range(copies)]
        _, revision_id = await seed_parsed_revision(
            self.db, project_id, source_key=f"manual-{parser}{suffix}", title=f"Manual {parser}",
            spans=[span(number, body) for number, body in enumerate(texts, start=1)], parser=parser,
        )
        (await self.db.get(KnowledgeSourceRevision, revision_id)).content_sha256 = digest
        self.db.add(KnowledgeRevisionScope(revision_id=revision_id, project_id=project_id, products=list(products)))
        if restricted:
            await restrict_source(
                self.db, project_id=project_id, source_key=f"manual-{parser}{suffix}", restriction="page_restriction"
            )
        await self.db.commit()
        bodies = {derive_evidence_key(revision_id, number): body for number, body in enumerate(texts, start=1)}
        self.index.seed_evidence(project_id, bodies)
        vectors = await self.embedder.embed(texts, EmbeddingPurpose.DOCUMENT)
        for key, vector in zip(bodies, vectors, strict=True):
            self.index.workspace_records(project_id)[key].update(
                products=list(products), acl_keys=["restricted"] if restricted else ["public"],
                vectors={SPACE.key: vector},
            )
        return revision_id

    def keep_vectors(self, revision_id: str, count: int, *, space_key: str = SPACE.key) -> None:
        # Only the first ``count`` spans stay embedded, in ``space_key``.
        records = self.index.workspace_records(self.authorized.project_id)
        own = sorted(
            (record for record in records.values() if record["revision_id"] == revision_id),
            key=lambda record: record["span_ordinal"],
        )
        for number, record in enumerate(own):
            vector = record["vectors"][SPACE.key]
            record["vectors"] = {space_key: vector} if number < count else {}

    async def found(self, modes=LEXICAL_MODES, **options) -> set[str]:
        result = await retrieve_workspace_evidence(
            self.db, runtime=self.runtime, authorized=self.authorized, query_text=QUERY, modes=modes, **options
        )
        return {item.revision_id for item in result.evidence}


@pytest.fixture
async def world(db):
    workspace_id = await seed_workspace(db)
    user_id = await seed_member(db, workspace_id=workspace_id)
    db.add(KnowledgeWorkspaceAclMarker(project_id=workspace_id, marker_version=ACL_MARKER_VERSION))
    db.add(KnowledgeWorkspaceVectorSpace(project_id=workspace_id, space_key=SPACE.key))
    await db.commit()
    authorized = await authorize_workspace(db, current_user=await fetch_user(db, user_id), workspace_id=workspace_id)
    return _World(db, authorized, user_id)


@pytest.mark.parametrize("docling_first", [True, False])
@pytest.mark.parametrize("modes", [LEXICAL_MODES, VECTOR_MODES])
async def test_docling_wins_before_the_result_bound(world, modes, docling_first) -> None:
    order = [(PARSER_NAME, 1), (SUPERSEDED_PARSER, 80)]
    revisions = {}
    for parser, copies in order if docling_first else reversed(order):
        revisions[parser] = await world.add(parser, copies=copies)

    assert await world.found(modes, limit=1) == {revisions[PARSER_NAME]}
    # Left out by the index itself, so 80 duplicate spans cannot fill its row bound.
    searches = [params for key, _, params in world.index.requests if key.startswith("search_evidence_")]
    assert searches and all(params["excluded_revisions"] == [revisions[SUPERSEDED_PARSER]] for params in searches)


async def test_hybrid_search_serves_only_the_docling_representation(world) -> None:
    preferred = await world.add(PARSER_NAME)
    await world.add(SUPERSEDED_PARSER)
    result = await hybrid_workspace_evidence(
        world.db, runtime=world.runtime, authorized=world.authorized, query_text=QUERY
    )
    assert [(hit.evidence.revision_id, hit.modes) for hit in result.evidence] == [(preferred, ("lexical", "vector"))]


@pytest.mark.parametrize("embedded", [0, 2])
async def test_an_incompletely_embedded_docling_copy_hides_nothing_from_vector_search(world, embedded) -> None:
    preferred = await world.add(PARSER_NAME, copies=3)
    old = await world.add(SUPERSEDED_PARSER)
    world.keep_vectors(preferred, embedded)

    assert await world.found(VECTOR_MODES) == ({preferred, old} if embedded else {old})
    # Lexical search needs no vectors: the complete projection still replaces the other copy.
    assert await world.found(LEXICAL_MODES) == {preferred}


@pytest.mark.parametrize("embedded", [0, 2])
async def test_hybrid_search_keeps_the_embedded_copy_until_docling_is_embedded(world, embedded) -> None:
    preferred = await world.add(PARSER_NAME, copies=3)
    old = await world.add(SUPERSEDED_PARSER)
    world.keep_vectors(preferred, embedded)

    result = await hybrid_workspace_evidence(
        world.db, runtime=world.runtime, authorized=world.authorized, query_text=QUERY
    )
    assert result.mode_states["vector"] == "ok"
    assert {hit.evidence.revision_id for hit in result.evidence} == {preferred, old}
    assert [hit.modes for hit in result.evidence if hit.evidence.revision_id == old] == [("vector",)]


async def test_vectors_of_another_space_do_not_complete_a_docling_copy(world) -> None:
    preferred = await world.add(PARSER_NAME)
    old = await world.add(SUPERSEDED_PARSER)
    world.keep_vectors(preferred, 1, space_key=embedding_space("bedrock_titan2_1024_v1").key)
    assert await world.found(VECTOR_MODES) == {old}


async def test_a_docling_copy_the_index_still_restricts_hides_nothing_from_vector_search(world) -> None:
    preferred = await world.add(PARSER_NAME)
    old = await world.add(SUPERSEDED_PARSER)
    for record in world.index.workspace_records(world.authorized.project_id).values():
        if record["revision_id"] == preferred:
            record["acl_keys"] = ["restricted"]
    assert await world.found(VECTOR_MODES) == {old}


async def test_vector_coverage_is_asked_only_about_copies_the_reader_may_see(world) -> None:
    await world.add(PARSER_NAME, restricted=True)
    old = await world.add(SUPERSEDED_PARSER)
    assert await world.found(VECTOR_MODES) == {old}
    assert COUNT_REVISION_VECTORS not in world.index.operation_keys()


async def test_different_bytes_and_a_lone_representation_are_untouched(world) -> None:
    old = await world.add(SUPERSEDED_PARSER)
    assert await world.found() == {old}
    other = await world.add(PARSER_NAME, digest=hashlib.sha256(b"another pdf").hexdigest())
    assert await world.found() == {old, other}


async def test_a_docling_copy_the_reader_may_not_see_hides_nothing(world) -> None:
    await world.add(PARSER_NAME, restricted=True)
    old = await world.add(SUPERSEDED_PARSER)
    assert await world.found() == {old}


async def test_a_docling_copy_outside_the_product_filter_hides_nothing(world) -> None:
    preferred = await world.add(PARSER_NAME, products=("alpha",))
    old = await world.add(SUPERSEDED_PARSER, products=("beta",))
    assert await world.found(products=["beta"]) == {old}
    assert await world.found(products=["alpha"]) == {preferred}
    assert await world.found() == {preferred}


async def test_a_docling_copy_that_is_no_longer_current_hides_nothing(world) -> None:
    preferred = await world.add(PARSER_NAME)
    old = await world.add(SUPERSEDED_PARSER)
    (await world.db.get(KnowledgeSourceRevision, preferred)).state = REVISION_STATE_SUPERSEDED
    await world.db.commit()
    assert await world.found() == {old}


async def test_a_partial_docling_parse_hides_nothing(world) -> None:
    preferred = await world.add(PARSER_NAME)
    old = await world.add(SUPERSEDED_PARSER)
    world.db.add(
        KnowledgeProjectionOutboxEntry(
            project_id=world.authorized.project_id, revision_id=preferred, operation=OUTBOX_OPERATION_PARSE_REVISION,
            state=OUTBOX_STATE_APPLIED, last_failure=PROJECTION_FAILURE_PARSER_PARTIAL,
        )
    )
    await world.db.commit()
    assert await world.found() == {preferred, old}


async def test_mcp_search_omits_the_duplicate_and_mcp_read_still_opens_it(world) -> None:
    preferred = await world.add(PARSER_NAME)
    old_key = derive_evidence_key(await world.add(SUPERSEDED_PARSER), 1)
    caller = McpCaller(
        user_id=world.user_id, grant_id="g1", scopes=("knowledge:read",), client_name="claude-code",
        workspace_header=world.authorized.project_id,
    )
    set_evidence_runtime(world.runtime)
    try:
        found = await run_governed_mcp_tool(
            world.db, caller=caller, tool_name="knowledge_search", arguments={"query": QUERY}
        )
        read = await run_governed_mcp_tool(
            world.db, caller=caller, tool_name="knowledge_read", arguments={"evidence_key": old_key}
        )
    finally:
        set_evidence_runtime(None)
    assert (found["state"], [item["revision_id"] for item in found["evidence"]]) == ("ok", [preferred])
    assert (read["state"], read["evidence_key"], read["current"]) == ("ok", old_key, True)
    window = await read_span_window(world.db, authorized=world.authorized, evidence_key=old_key)
    assert window.text == "The failover drill, part 0."


async def test_duplicate_docling_uploads_keep_one_complete_visible_copy(world):
    first = await world.add(PARSER_NAME, copies=2)
    await world.add(PARSER_NAME, suffix="-copy")
    await world.add(PARSER_NAME, suffix="-private", copies=5, restricted=True)
    assert await world.found() == {first}


async def test_duplicate_fallback_uploads_leave_one_when_no_docling_is_available(world):
    first = await world.add(SUPERSEDED_PARSER, copies=2)
    await world.add(SUPERSEDED_PARSER, suffix="-copy")
    assert await world.found() == {first}
