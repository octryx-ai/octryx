"""Questions that need several pieces of evidence: hit, recall and chain completeness are separate results."""

from __future__ import annotations

import asyncio
import json

import pytest

from app.services.knowledge.eval import golden as golden_module
from app.services.knowledge.eval import run as runner
from app.services.knowledge.eval.metrics import ConfigurationReport, QueryOutcome

QUERY = {"id": "q1", "lang": "en", "question": "What changed?", "source": "guide", "passage": "first fact"}
SECOND = {"source": "notes", "passage": "second fact"}


def _load(monkeypatch, tmp_path, *queries: dict):
    sources = {
        key: {"file": f"{key}.md", "title": key.title(), "url": f"https://example.com/{key}", "products": "demo"}
        for key in ("guide", "notes")
    }
    document = {"corpus": "demo", "sources": sources, "queries": list(queries)}
    (tmp_path / "demo.json").write_text(json.dumps(document), encoding="utf-8")
    monkeypatch.setattr(golden_module, "GOLDEN_DIR", tmp_path)
    return golden_module.load_golden_set("demo")


def _evaluate(monkeypatch, golden, hits: list[tuple[str, str]]) -> ConfigurationReport:
    async def _hits(*_args):
        return hits

    monkeypatch.setattr(runner, "_hits", _hits)
    return asyncio.run(runner._evaluate(None, None, None, golden, "demo", "lexical"))


def test_one_of_two_required_pieces_is_a_hit_with_half_the_recall_and_an_incomplete_chain(monkeypatch, tmp_path):
    golden = _load(monkeypatch, tmp_path, {**QUERY, "additional_evidence": [SECOND]})
    # The second passage in the wrong source does not count.
    report = _evaluate(monkeypatch, golden, [("Guide", "The first fact."), ("Guide", "The second fact.")])
    assert report.outcomes[0].evidence_ranks == (1, None)
    summary = report.summary()
    assert summary["hit@5"] == 1.0
    assert summary["recall@5"] == 0.5
    assert summary["complete_chain@5"] == 0.0
    assert summary["incomplete_chains@5"] == ["q1"]
    assert summary["misses"] == []


def test_both_required_pieces_complete_the_chain(monkeypatch, tmp_path):
    golden = _load(monkeypatch, tmp_path, {**QUERY, "additional_evidence": [SECOND]})
    report = _evaluate(monkeypatch, golden, [("Notes", "The second fact."), ("Other", ""), ("Guide", "First fact.")])
    assert report.outcomes[0].evidence_ranks == (3, 1) and report.outcomes[0].first_correct_rank == 1
    summary = report.summary()
    assert summary["hit@5"] == summary["recall@5"] == summary["complete_chain@5"] == 1.0
    assert summary["incomplete_chains@5"] == []


def test_evidence_below_the_cutoff_does_not_complete_the_chain():
    report = ConfigurationReport("x", [QueryOutcome("a", "en", 5, 10, 1.0, evidence_ranks=(5, 6))])
    summary = report.summary()
    assert (summary["hit@5"], summary["recall@5"], summary["complete_chain@5"]) == (1.0, 0.5, 0.0)


def test_a_single_evidence_query_keeps_its_format_and_equal_hit_and_recall(monkeypatch, tmp_path):
    golden = _load(monkeypatch, tmp_path, QUERY)
    assert golden.queries[0].additional_evidence == ()
    assert len(golden.queries[0].required_evidence) == 1
    found = _evaluate(monkeypatch, golden, [("Other", ""), ("Guide", "The FIRST fact.")])
    assert found.outcomes[0].first_correct_rank == 2
    outcomes = [*found.outcomes, QueryOutcome("old", "de", None, 0, 2.0), QueryOutcome("late", "de", 7, 10, 2.0)]
    summary = ConfigurationReport("x", outcomes).summary()
    assert summary["hit@5"] == summary["recall@5"] == summary["complete_chain@5"] == 0.333
    assert summary["misses"] == ["old"] and summary["incomplete_chains@5"] == ["old", "late"]


def test_a_missing_latency_stays_unknown():
    unknown = QueryOutcome("a", "en", 1, 1, None)
    summary = ConfigurationReport("x", [unknown]).summary()
    assert summary["p50_ms"] is None and summary["p95_ms"] is None and summary["latency_unknown"] == 1

    mixed = ConfigurationReport("x", [unknown, QueryOutcome("b", "en", 1, 1, 40.0)]).summary()
    assert mixed["p50_ms"] == mixed["p95_ms"] == 40.0 and mixed["latency_unknown"] == 1

    measured_zero = ConfigurationReport("x", [QueryOutcome("c", "en", 1, 1, 0.0)]).summary()
    assert measured_zero["p50_ms"] == 0.0 and measured_zero["latency_unknown"] == 0


def test_a_contradictory_outcome_is_refused():
    with pytest.raises(ValueError, match="contradicts"):
        QueryOutcome("a", "en", 1, 5, 1.0, evidence_ranks=(None, 2))


@pytest.mark.parametrize(
    ("entry", "message"),
    [
        ({"source": "missing", "passage": "x"}, "undeclared sources"),
        ({"source": "notes", "passage": "  "}, "blank passage"),
        ({"source": "guide", "passage": "FIRST fact"}, "repeats"),
    ],
)
def test_malformed_additional_evidence_is_refused(monkeypatch, tmp_path, entry, message):
    with pytest.raises(ValueError, match=message):
        _load(monkeypatch, tmp_path, {**QUERY, "additional_evidence": [entry]})


def test_equivalent_sources_count_once_per_required_group(monkeypatch, tmp_path):
    alternative = {"source": "notes", "passage": "equivalent evidence"}
    query = {**QUERY, "alternatives": [alternative], "additional_evidence": [SECOND]}
    golden = _load(monkeypatch, tmp_path, query)
    hits = [("Notes", "Equivalent evidence."), ("Guide", "First fact.")]
    report = _evaluate(monkeypatch, golden, hits)
    assert report.outcomes[0].required_ranks == (1, None)
    assert report.summary()["recall@5"] == 0.5
    with pytest.raises(ValueError, match="repeats"):
        _load(monkeypatch, tmp_path, {**query, "alternatives": [SECOND]})
