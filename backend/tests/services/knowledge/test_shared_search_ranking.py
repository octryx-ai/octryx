"""The HTTP search and the agent tool answer from one path, and both name how the answer was ranked."""

from __future__ import annotations

from dataclasses import replace

import pytest

from app.api.routes.knowledge.knowledge_evidence_search import EvidenceSearchRequest, _hybrid_search
from app.services.knowledge.access.authorization import authorize_workspace
from app.services.knowledge.embedding.port import EmbeddingError, EmbeddingState
from app.services.knowledge.ingestion.text_ingest import ingest_text_source
from app.services.knowledge.projection.projector import EvidenceProjector
from app.services.knowledge.rerank import availability
from app.services.knowledge.rerank.bedrock import RerankScore
from app.services.knowledge.rerank.catalog import reranker_spec
from app.services.knowledge.rerank.selection import RerankerRuntime
from app.services.knowledge.retrieval import hybrid
from app.services.knowledge.retrieval.ranking_status import RankingPath, ranking_status
from app.tools.knowledge_evidence.search import KnowledgeSearchTool
from tests.knowledge_evidence_runtime_support import build_runtime
from tests.knowledge_evidence_seed_support import fetch_user, seed_member, seed_workspace, tool_context
from tests.knowledge_runtime_support import set_evidence_runtime

SPEC = reranker_spec("bedrock_cohere_rerank35_v1")
TEXT = b"The failover drill runs on Monday.\n\nThe failover drill needs two people.\n\nReport each failover drill.\n"


class Reranker:
    def __init__(self, failure: EmbeddingState | None = None) -> None:
        self.failure = failure

    async def rerank(self, query: str, documents: list[str]) -> list[RerankScore]:
        if self.failure is not None:
            raise EmbeddingError(self.failure, "test")
        last = len(documents) - 1
        return [RerankScore(index=last - rank, relevance=0.9 - rank / 100) for rank in range(len(documents))]


@pytest.fixture(autouse=True)
def _admitted(monkeypatch):
    async def admit(*_args, **_kwargs):
        return None

    monkeypatch.setattr(hybrid, "admit_remote", admit)
    availability.reset_rerank_availability()
    yield
    availability.reset_rerank_availability()
    set_evidence_runtime(None)


async def _both(db, reranker: Reranker | None, query="failover drill") -> tuple[dict, dict]:
    workspace_id = await seed_workspace(db)
    user_id = await seed_member(db, workspace_id=workspace_id, role="admin")
    authorized = await authorize_workspace(db, current_user=await fetch_user(db, user_id), workspace_id=workspace_id)
    runtime, _, _ = build_runtime()
    await ingest_text_source(
        db, runtime=runtime, authorized=authorized, source_key="drill", display_title="Drill",
        declared_media_type="text/markdown", data=TEXT, created_by=user_id,
    )
    while await EvidenceProjector(runtime).project_once(db, worker_id="test") is not None:
        pass
    if reranker is not None:
        runtime = replace(runtime, reranker=RerankerRuntime(spec=SPEC, reranker=reranker))
    set_evidence_runtime(runtime)
    http = await _hybrid_search(db, runtime, authorized, EvidenceSearchRequest(query_text=query))
    context = tool_context(user_id=user_id, project_id=workspace_id, project_ids=[workspace_id], db=db)
    tool = await KnowledgeSearchTool().execute({"query": query}, context)
    return http, tool


def _keys(answer: dict) -> list[str]:
    return [item["evidence_key"] for item in answer["evidence"]]


@pytest.mark.parametrize(("reranker", "ranking"), [
    (Reranker(), {"path": "reranked", "rerank_states": []}),
    (None, {"path": "fused", "rerank_states": ["needs_configuration"]}),
    (Reranker(EmbeddingState.UNAVAILABLE), {"path": "fused_fallback", "rerank_states": ["unavailable"]}),
    (Reranker(EmbeddingState.CONTRACT_VIOLATION),
     {"path": "fused_fallback", "rerank_states": ["contract_violation"]}),
])
async def test_both_clients_return_the_same_candidates_and_ranking_path(db, reranker, ranking):
    http, tool = await _both(db, reranker)
    assert len(_keys(http)) == 3
    assert _keys(http) == _keys(tool)
    assert http["ranking"] == tool["ranking"] == ranking
    assert http["mode_states"] == tool["mode_states"]
    # Relevance is only reported when the reranker gave one.
    assert all((item["relevance"] is not None) == (ranking["path"] == "reranked") for item in http["evidence"])


def test_one_workspace_without_a_rerank_makes_the_whole_answer_a_fallback():
    ok, down = {"lexical": "ok", "rerank": "ok"}, {"lexical": "ok", "rerank": "unavailable"}
    status = ranking_status({"a": ok, "b": down})
    assert (status.path, status.rerank_states) == (RankingPath.FUSED_FALLBACK, ("unavailable",))
    # A Workspace that did not answer has no say in how the others were ranked.
    assert ranking_status({"a": ok, "b": {"state": "unavailable"}}).path is RankingPath.RERANKED
    assert ranking_status({"b": {"state": "unavailable"}}).path is RankingPath.NOT_RANKED
    assert ranking_status({"a": {"lexical": "ok"}}).rerank_states == ("unknown",)


async def test_decision_second_pass_has_the_same_candidates(db):
    http, tool = await _both(db, Reranker(), "why failover drill")
    assert http["research"]["variant"] == "searched"
    assert http["research"] == tool["research"]
    assert _keys(http) == _keys(tool) and _keys(http)
