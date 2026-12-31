"""The CPU reranker is opt-in, bounded, and subject to the same workspace policy."""

from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.models.project.knowledge_parsing import SPAN_KIND_CODE
from app.services.knowledge.embedding.port import EmbeddingError, EmbeddingState
from app.services.knowledge.rerank import admission_state, selection
from app.services.knowledge.rerank.bedrock import RerankScore
from app.services.knowledge.rerank.catalog import reranker_spec
from app.services.knowledge.retrieval import hybrid
from tests.services.knowledge.test_knowledge_rerank_fail_fast import _hits

KEY = "local_minilm_v2"
DIR = "OCTRYX_KNOWLEDGE_RERANKER_DIR"


def test_missing_directory_does_not_contact_a_remote_client(monkeypatch, tmp_path):
    monkeypatch.setattr(selection, "build_reranker_client", lambda *_: pytest.fail("unexpected remote client"))
    for path in ("", "relative", str(tmp_path)):
        env = {selection.RERANKER_ENV: KEY, DIR: path}
        with pytest.raises(EmbeddingError) as caught:
            selection.reranker_from_environment(env)
        assert caught.value.reason == "reranker_artifacts_missing"
        assert admission_state.reranker_runtime_precondition(env)["hold_reason"] == caught.value.reason


@pytest.mark.parametrize("term", ["src/Example.py", "Example.py", "get_value"])
async def test_exact_code_hit_survives_the_candidate_cap_and_low_score(monkeypatch, term):
    spec = replace(reranker_spec(KEY), max_documents=2)
    a, b = _hits()
    exact = replace(a, evidence=replace(a.evidence, evidence_key="code", kind=SPAN_KIND_CODE,
                                        source_title="source:src/Example.py", section_path=("get_value",)))
    scorer = AsyncMock(return_value=[RerankScore(1, 0.99), RerankScore(0, 0.0)])
    runtime = SimpleNamespace(reranker=selection.RerankerRuntime(spec, SimpleNamespace(rerank=scorer)))
    monkeypatch.setattr(hybrid, "admit_remote", AsyncMock())
    states = {}
    ranked = await hybrid._reranked(None, runtime, SimpleNamespace(admission_project_id="ws"),
                                    f"Find `{term}`", [a, b, exact], states)
    assert ranked[0].evidence.evidence_key == "code" and states["rerank"] == "ok"
    assert ranked[0].relevance > ranked[1].relevance
    assert {item.evidence.evidence_key for item in ranked} == {"code", "k1", "k2"}


async def test_local_policy_denial_never_invokes_inference(monkeypatch):
    scorer = AsyncMock()
    runtime = SimpleNamespace(reranker=selection.RerankerRuntime(reranker_spec(KEY), SimpleNamespace(rerank=scorer)))
    refusal = EmbeddingError(EmbeddingState.DENIED, "forbidden")
    monkeypatch.setattr(hybrid, "admit_remote", AsyncMock(side_effect=refusal))
    states = {}
    ranked = await hybrid._reranked(None, runtime, SimpleNamespace(admission_project_id="ws"), "query", _hits(), states)
    assert ranked == _hits() and states["rerank"] == "denied"
    scorer.assert_not_awaited()


def test_local_selection_accepts_only_mounted_files(monkeypatch, tmp_path):
    from app.services.knowledge.rerank import local

    for name in (local.MODEL, local.TOKENIZER):
        (tmp_path / name).touch()
    env = {selection.RERANKER_ENV: KEY, DIR: str(tmp_path)}
    monkeypatch.setattr(selection, "build_reranker_client", lambda *_: pytest.fail("unexpected remote client"))
    monkeypatch.setattr(local, "find_spec", lambda _package: None)
    assert admission_state.reranker_runtime_precondition(env)["hold_reason"] == "reranker_runtime_missing"
    monkeypatch.setattr(local, "find_spec", lambda _package: object())
    assert admission_state.reranker_runtime_precondition(env)["state"] == "ok"
    assert isinstance(selection.reranker_from_environment(env).reranker, local.LocalReranker)


async def test_busy_worker_keeps_fused_order_without_suspending_reranking(monkeypatch, tmp_path):
    from threading import BoundedSemaphore

    from app.services.knowledge.rerank import availability, local

    spec = reranker_spec(KEY)
    monkeypatch.setattr(local, "_SLOTS", BoundedSemaphore(0))
    monkeypatch.setattr(hybrid, "admit_remote", AsyncMock())
    runtime = SimpleNamespace(reranker=selection.RerankerRuntime(spec, local.LocalReranker(spec, tmp_path)))
    states = {}
    ranked = await hybrid._reranked(None, runtime, SimpleNamespace(admission_project_id="ws"), "query", _hits(), states)
    assert ranked == _hits() and states["rerank"] == "limit_exceeded"
    assert not availability.rerank_suspended(spec.key)


async def test_session_failure_is_sanitized_and_releases_capacity(monkeypatch, tmp_path):
    from threading import BoundedSemaphore

    from app.services.knowledge.rerank import local

    def unavailable(_path):
        raise RuntimeError("private model failure")

    monkeypatch.setattr(local, "_SLOTS", BoundedSemaphore(1))
    monkeypatch.setattr(local, "_load", unavailable)
    scorer = local.LocalReranker(reranker_spec(KEY), tmp_path)
    with pytest.raises(EmbeddingError) as caught:
        await scorer.rerank("question", ["content"])
    assert caught.value.state == EmbeddingState.UNAVAILABLE and "private" not in str(caught.value)
    monkeypatch.setattr(local, "_load", lambda _: (None, None))
    batches = []

    def evaluate(_tokenizer, _session, query, documents):
        batches.append(len(documents))
        assert len(query) <= 1024 and all(len(text) <= scorer.spec.max_document_chars for text in documents)
        return [0.5] * len(documents)

    monkeypatch.setattr(local, "_batch", evaluate)
    scores = await scorer.rerank("x" * 2000, ["d" * 3000] * 9)
    assert batches == [4, 4, 1] and [row.index for row in scores] == list(range(9))
    with pytest.raises(EmbeddingError) as rejected:
        await scorer.rerank("query", ["text"] * (scorer.spec.max_documents + 1))
    assert rejected.value.state == EmbeddingState.LIMIT_EXCEEDED


def test_a_different_directory_or_suffix_is_not_an_exact_file_match():
    evidence = replace(_hits()[0].evidence, kind=SPAN_KIND_CODE, source_title="source:lib/Example.py")
    assert not hybrid._exact_code("Read src/Example.py", evidence)
    assert not hybrid._exact_code("Read Example.py.bak", evidence)
    assert hybrid._exact_code("Read lib/Example.py.", evidence)


@pytest.mark.parametrize("name", ["tokenizer.json", "model_quantized.onnx"])
def test_corrupt_reranker_artifact_is_rejected_before_loading(tmp_path, name):
    from app.services.knowledge.rerank import local

    path = tmp_path / name
    path.write_bytes(b"invalid")
    with pytest.raises(EmbeddingError) as exc:
        local._verified(path)
    assert exc.value.state == EmbeddingState.NEEDS_CONFIGURATION
