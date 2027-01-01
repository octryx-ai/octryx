"""The remote Git limit is opt-in and spans remain citable through the last byte."""

import pytest
from pydantic import ValidationError

from app.api.routes.knowledge._knowledge_connector_http import ConnectorConfigBody
from app.services.knowledge.code.chunking import derive_code_spans
from app.services.knowledge.embedding.catalog import embedding_space
from app.services.knowledge.embedding.port import EmbeddingPurpose, EmbeddingRuntime, checked_inputs
from app.services.knowledge.ledger.errors import InvalidEvidenceRequestError
from app.services.knowledge.projection.projector import EvidenceProjector
from app.services.knowledge.retrieval.evidence import retrieve_workspace_evidence
from app.services.knowledge.sources.sync.service import configure_connector
from tests.knowledge_evidence_runtime_support import build_runtime
from tests.services.knowledge.test_knowledge_git_repository_source import (
    SHA,
    FakeGitHub,
    _config,
    _run,
    _setup,
    dns,  # noqa: F401
)

LIMIT = 8 * 1024 * 1024


class _EmbeddingProbe:
    space = embedding_space("local_mlminilm_384_v1")
    documents = 0
    terminal = False

    async def embed(self, texts, purpose):
        checked_inputs(embedding_space("bedrock_cohere_ml3_1024_v1"), texts, purpose)
        if purpose == EmbeddingPurpose.DOCUMENT:
            self.documents += len(texts)
            self.terminal |= any("terminalmarker" in text for text in texts)
        return [[1.0] + [0.0] * (self.space.dimensions - 1) for _ in texts]


def test_git_scope_and_request_share_limits():
    assert _config(max_file_bytes=None).scope["max_file_bytes"] == 512 * 1024
    assert _config(max_file_bytes=LIMIT).scope["max_file_bytes"] == LIMIT
    assert ConnectorConfigBody(kind="git_repository", max_file_bytes=LIMIT).max_file_bytes == LIMIT
    with pytest.raises(InvalidEvidenceRequestError):
        _config(max_file_bytes=LIMIT + 1)
    with pytest.raises(ValidationError):
        ConnectorConfigBody(kind="git_repository", max_file_bytes=LIMIT + 1)


def test_long_line_and_dense_lines_preserve_the_text():
    for text in ("x" * LIMIT, "x\n" * 150_000):
        spans = derive_code_spans(text, "sql")
        assert len(spans) <= 8400
        assert all(text[span.char_start:span.char_end] == span.text for span in spans)
        assert "".join(span.text for span in spans).replace("\n", "") == text.replace("\n", "")
        assert spans[0].line_start == 1
        assert spans[-1].line_end == max(1, text.count("\n"))


async def test_large_sql_projects_through_the_final_line(db, dns):  # noqa: F811
    authorized, actor, _, rows = await _setup(db)
    probe = _EmbeddingProbe()
    runtime, _, _ = build_runtime(embedding=EmbeddingRuntime(space=probe.space, embedder=probe))
    setup = authorized, actor, runtime, rows
    row = await configure_connector(db, authorized=authorized, config=_config("large", max_file_bytes=LIMIT),
                                    actor_id=actor)
    remote = FakeGitHub()
    line = b"SELECT 1;\n"
    end = b"SELECT terminalmarker;\n"
    count, pad = divmod(LIMIT - len(end), len(line))
    data = line * count + b" " * pad + end
    remote.trees[SHA] = {"path/" * 30 + "large.sql": data, "over.sql": data + b"1"}
    run = await _run(db, setup, remote, row)
    assert run.report["created"] == 1 and run.report["failed"] == 0
    assert run.report["skipped_reasons"] == {"skipped_too_large": 1}
    projector = EvidenceProjector(runtime)
    for _ in range(230):
        if await projector.project_once(db, worker_id="test") is None:
            break
    else:
        pytest.fail("projection did not finish")
    assert probe.documents > 2000 and probe.terminal
    result = await retrieve_workspace_evidence(db, runtime=runtime, authorized=authorized, query_text="terminalmarker")
    hit = next(item for item in result.evidence if "terminalmarker" in item.text)
    assert hit.line_end == count + 1


def test_smaller_sql_also_leaves_room_for_a_maximum_length_path():
    from app.services.knowledge.code.retrieval_text import code_embedding_text
    from app.services.knowledge.ingestion.spans import MAX_DISPLAY_TITLE_CHARS

    path = "a" * (MAX_DISPLAY_TITLE_CHARS - 4) + ".sql"
    chunks = derive_code_spans("SELECT '" + "a" * 2000 + "';", "sql")
    texts = [code_embedding_text(chunk.text, path=path, section_path=chunk.section_path) for chunk in chunks]
    checked_inputs(embedding_space("bedrock_cohere_ml3_1024_v1"), texts, EmbeddingPurpose.DOCUMENT)
