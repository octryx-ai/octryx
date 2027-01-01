"""Contract: ``rerank_candidate`` lets a scoped search skip local inference only when reranking cannot change which
candidates the caller observes, nor whether the answer filled its limit."""

from __future__ import annotations

from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.services.knowledge.access.authorization import AuthorizedWorkspace, parse_workspace_id
from app.services.knowledge.access.bindings import BoundSource, KnowledgeScope
from app.services.knowledge.embedding.port import EmbeddingError, EmbeddingState
from app.services.knowledge.rerank import availability
from app.services.knowledge.rerank.bedrock import RerankScore
from app.services.knowledge.rerank.catalog import RerankerSpec
from app.services.knowledge.retrieval import hybrid
from app.services.knowledge.retrieval.evidence import LEXICAL_MODES, CitedEvidence, EvidenceRetrieval
from app.services.knowledge.retrieval.ranking_status import RankingPath, ranking_status
from app.services.knowledge.retrieval.scoped import STATE_OUTSIDE_BINDING, scoped_evidence

pytestmark = pytest.mark.asyncio

LIMIT = 8
PRIMARY = "11111111-1111-4111-8111-111111111111"
SOURCE = "22222222-2222-4222-8222-222222222222"
LOCAL = RerankerSpec(
    key="test_local_v1", provider="local", model="test-model", data_policy_class="restricted",
    max_documents=24, max_document_chars=2000, min_relevance=0.0,
)
REMOTE = replace(LOCAL, key="test_remote_v1", provider="bedrock")


class FakeModel:
    # Scores later documents higher, so a reranked answer is visibly not in fused order.

    def __init__(self) -> None:
        self.batches: list[list[str]] = []

    async def rerank(self, query: str, documents: list[str]) -> list[RerankScore]:
        self.batches.append(list(documents))
        total = len(documents) + 1
        return [RerankScore(index=i, relevance=(i + 1) / total) for i in range(len(documents))]


class Candidates:
    def __init__(self, *keys: str) -> None:
        self.keys = set(keys)
        self.seen: list[CitedEvidence] = []

    def __call__(self, evidence: CitedEvidence) -> bool:
        self.seen.append(evidence)
        return evidence.evidence_key in self.keys


def _key(n: int) -> str:
    return f"rev:{n}"


def _pool(count: int, *, duplicate: bool = False) -> list[CitedEvidence]:
    pool = [
        CitedEvidence(
            evidence_key=_key(n), text=f"passage {n}", citation=f"c{n}", revision_id="rev", span_ordinal=n,
            content_sha256="b" * 64, source_title="Doc", source_url=None, score=0.9,
            char_start=n * 100, char_end=n * 100 + 9,
        )
        for n in range(count)
    ]
    if duplicate:
        # Another key for the very same passage, both at the top of the fused order.
        pool[1] = replace(pool[0], evidence_key=_key(1), citation="c1", span_ordinal=1)
    return pool


def _workspace(project_id: str, *, reader: str | None = None) -> AuthorizedWorkspace:
    return AuthorizedWorkspace(parse_workspace_id(project_id), project_id, "member", on_behalf_of=reader)


def _scope(*, sources: tuple[BoundSource, ...] = (), skipped: dict[str, str] | None = None) -> KnowledgeScope:
    return KnowledgeScope(_workspace(PRIMARY), "Own", sources, skipped or {})


def _source(*products: str) -> BoundSource:
    return BoundSource(_workspace(SOURCE, reader=PRIMARY), "Library", products)


@pytest.fixture(autouse=True)
def _admitted(monkeypatch):
    availability.reset_rerank_availability()

    async def admit(*_args, **_kwargs) -> None:
        return None

    monkeypatch.setattr(hybrid, "admit_remote", admit)
    yield
    availability.reset_rerank_availability()


@pytest.fixture
def search(monkeypatch):
    async def run(pool: list[CitedEvidence], *, spec: RerankerSpec = LOCAL, scope: KnowledgeScope | None = None,
                  **options):
        async def retrieve(_db, *, authorized, query_text, limit, modes, **_filters) -> EvidenceRetrieval:
            # The last hit is vector-only and ranks last, so only the full fused pool contains it.
            hits = pool[:-1] if modes == LEXICAL_MODES else pool
            return EvidenceRetrieval(authorized.project_id, query_text, limit, tuple(hits[:limit]), 0)

        monkeypatch.setattr(hybrid, "retrieve_workspace_evidence", retrieve)
        model = FakeModel()
        runtime = SimpleNamespace(
            embedding=SimpleNamespace(space=SimpleNamespace(min_similarity=0.5)),
            reranker=SimpleNamespace(spec=spec, reranker=model),
        )
        result = await scoped_evidence(
            None, runtime=runtime, scope=scope or _scope(), query_text=options.pop("query_text", "query"),
            limit=LIMIT, **options
        )
        return result, model

    return run


def _keys(result) -> list[str]:
    return [item.hit.evidence.evidence_key for item in result.evidence]


def _observable(result, candidates: Candidates) -> tuple[list[str], bool]:
    anchors = [key for key in _keys(result) if key in candidates.keys]
    return anchors, len(result.evidence) >= result.limit


def _rerank_state(result) -> str:
    return result.workspace_states[PRIMARY]["rerank"]


@pytest.mark.parametrize("count", [7, 8, 9])
@pytest.mark.parametrize("options", [{}, {"rerank_candidate": None}])
async def test_without_a_predicate_every_search_is_reranked(search, count, options) -> None:
    result, model = await search(_pool(count), **options)
    assert len(model.batches) == 1 and len(model.batches[0]) == count
    assert _rerank_state(result) == "ok"
    assert _keys(result) == [_key(n) for n in reversed(range(count))][:LIMIT], "relevance orders the answer"


@pytest.mark.parametrize(("count", "duplicate"), [(1, False), (7, False), (8, False), (9, False), (7, True), (8, True)])
async def test_inference_is_skipped_when_it_cannot_matter(search, count, duplicate) -> None:
    pool = _pool(count, duplicate=duplicate)
    none = Candidates()
    result, model = await search(pool, rerank_candidate=none)

    assert model.batches == []
    assert all(type(item) is CitedEvidence for item in none.seen)
    assert {item.evidence_key for item in none.seen} == {item.evidence_key for item in pool}, "the full pool is checked"
    expected = [_key(n) for n in range(count) if not (duplicate and n == 1)]
    assert _keys(result) == expected[:LIMIT], "the fused order stands"

    default, _ = await search(pool)
    assert _observable(result, none) == _observable(default, none)


async def test_a_skip_is_visible_and_never_reported_as_reranker_health(search) -> None:
    # An expired suspension: only a recorded success removes it, only a recorded failure renews it.
    expired = availability._now() - 1
    availability._suspended_until[LOCAL.key] = expired

    result, model = await search(_pool(7), rerank_candidate=Candidates())

    assert model.batches == []
    assert _rerank_state(result) and _rerank_state(result) != "ok"
    assert ranking_status(result.workspace_states).path is RankingPath.FUSED
    assert all(item.hit.relevance is None for item in result.evidence)
    assert availability._suspended_until == {LOCAL.key: expired}


async def test_duplicates_in_a_pool_over_the_limit_need_inference(search) -> None:
    pool = _pool(9, duplicate=True)
    none = Candidates()
    result, model = await search(pool, rerank_candidate=none)
    assert len(model.batches) == 1 and _rerank_state(result) == "ok"
    # The fused cut keeps both copies and merges to seven; the reranked cut fills the limit.
    assert _observable(result, none) == ([], True)

    default, _ = await search(pool)
    assert result.evidence == default.evidence


@pytest.mark.parametrize("count", [7, 8, 9])
@pytest.mark.parametrize("duplicate", [False, True])
@pytest.mark.parametrize("position", ["first", "last"])
async def test_any_candidate_keeps_the_reranked_answer(search, count, duplicate, position) -> None:
    pool = _pool(count, duplicate=duplicate)
    candidates = Candidates(pool[0 if position == "first" else -1].evidence_key)
    result, model = await search(pool, rerank_candidate=candidates)
    assert len(model.batches) == 1 and _rerank_state(result) == "ok"

    default, _ = await search(pool)
    assert result.evidence == default.evidence and result.workspace_states == default.workspace_states
    assert _observable(result, candidates) == _observable(default, candidates)


async def test_a_candidate_beyond_the_answer_and_the_model_cap_still_counts(search) -> None:
    pool = _pool(12)
    candidates = Candidates(_key(11))
    spec = replace(LOCAL, max_documents=2)
    result, model = await search(pool, spec=spec, rerank_candidate=candidates)
    assert [len(batch) for batch in model.batches] == [2]

    default, _ = await search(pool, spec=spec)
    assert result.evidence == default.evidence


async def test_an_empty_pool_is_answered_as_before(search) -> None:
    none = Candidates()
    result, model = await search([], rerank_candidate=none)
    default, _ = await search([])
    assert model.batches == [] and none.seen == [] and result.evidence == ()
    assert result.workspace_states == default.workspace_states


@pytest.mark.parametrize(
    ("scope", "products", "calls", "source_state"),
    [
        (_scope(sources=(_source(),)), None, 2, None),
        (_scope(sources=(_source("alpha"),)), ["beta"], 1, STATE_OUTSIDE_BINDING),
        (_scope(skipped={SOURCE: "classification_unresolved"}), None, 1, "classification_unresolved"),
    ],
    ids=["bound source", "source outside its products", "skipped source"],
)
async def test_a_scope_wider_than_the_primary_is_always_reranked(search, scope, products, calls, source_state) -> None:
    result, model = await search(_pool(7), scope=scope, products=products, rerank_candidate=Candidates())
    assert len(model.batches) == calls and _rerank_state(result) == "ok"
    if source_state is None:
        assert result.workspace_states[SOURCE]["rerank"] == "ok"
    else:
        assert result.workspace_states[SOURCE] == {"state": source_state}

    default, _ = await search(_pool(7), scope=scope, products=products)
    assert result.evidence == default.evidence


@pytest.mark.parametrize("count", [7, 8, 9])
async def test_a_remote_reranker_is_never_skipped(search, count) -> None:
    result, model = await search(_pool(count), spec=REMOTE, rerank_candidate=Candidates())
    assert len(model.batches) == 1 and _rerank_state(result) == "ok"

    default, _ = await search(_pool(count), spec=REMOTE)
    assert result.evidence == default.evidence


@pytest.mark.parametrize("candidates", [(), (_key(0),)], ids=["no candidate", "candidate"])
async def test_a_suspended_reranker_stays_visibly_unavailable(search, candidates) -> None:
    availability.record_rerank_unavailable(LOCAL.key)
    result, model = await search(_pool(7), rerank_candidate=Candidates(*candidates))
    assert model.batches == [] and _rerank_state(result) == "unavailable"
    assert availability.rerank_suspended(LOCAL.key), "a search that ran no inference does not lift the suspension"


@pytest.mark.parametrize("candidates", [(), (_key(0),)], ids=["no candidate", "candidate"])
async def test_a_policy_denial_stays_visible(search, monkeypatch, candidates) -> None:
    async def deny(*_args, **_kwargs) -> None:
        raise EmbeddingError(EmbeddingState.DENIED, "forbidden")

    monkeypatch.setattr(hybrid, "admit_remote", deny)
    result, model = await search(_pool(7), rerank_candidate=Candidates(*candidates))
    assert model.batches == [] and _rerank_state(result) == "denied", "a skip never hides the refusal"
    assert _keys(result) == [_key(n) for n in range(7)]


async def test_issue_then_file_search_preserves_verified_hits_and_limits(search, monkeypatch) -> None:
    from app.services import code_decisions as decisions

    read = SimpleNamespace(current=True, passages=[(_key(9), "example.py")], source_title="Doc", citation="c9")
    monkeypatch.setattr(decisions, "scoped_read", AsyncMock(return_value=(PRIMARY, read)))
    monkeypatch.setattr(decisions, "tail_window_keys", AsyncMock(return_value=(_key(9), _key(9))))

    async def run(optimize):
        calls, limits = [], []

        async def fetch(db, *, query_text, rerank_candidate, **kwargs):
            pool = _pool(9)
            if query_text == "example.py":
                pool.append(replace(_pool(10)[9], text=query_text))
            predicate = rerank_candidate if optimize else None
            result, model = await search(pool, query_text=query_text, rerank_candidate=predicate)
            calls.append(len(model.batches))
            return result

        monkeypatch.setattr(decisions, "scoped_evidence", fetch)
        history = {"commits": [{"references": ["REF-1"]}]}
        sources = await decisions._read_sources(None, _scope(), None, {"path": "example.py"}, history, limits)
        return calls, sources, limits

    full, fast = await run(False), await run(True)
    assert full[0] == [1, 1] and fast[0] == [0, 1]
    assert full[1:] == fast[1:] and fast[1][1] == {_key(9): "example.py"}
