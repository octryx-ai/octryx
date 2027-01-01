from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.services.knowledge.ledger.errors import EvidenceRecordNotFoundError
from app.services.knowledge.retrieval import research
from app.services.knowledge.retrieval.scoped import ScopedRetrieval
from app.services.knowledge.temporal.decision_evidence import decision_context, parse_day


def item(key, workspace="w", url="https://tracker.example/browse/REF-12"):
    evidence = SimpleNamespace(evidence_key=key, source_title="REF-12: Review", source_url=url, span_ordinal=1)
    return SimpleNamespace(workspace_id=workspace, hit=SimpleNamespace(evidence=evidence))


@pytest.mark.parametrize("query", ["REF-12 failure report", "src/why/file.txt", "why", "abc def ghi", "a" * 501])
def test_exact_or_unrelated_queries_are_unchanged(query):
    assert research.reformulate(query, "Demo") is None


async def test_budget_identity_and_filters(monkeypatch):
    result = ScopedRetrieval("Demo Ausfall nach Änderung", 3, (item("a"), item("b"), item("c")))
    extra = ScopedRetrieval("outage nach change", 3, (item("a"), item("d"), item("b")))
    search = AsyncMock(return_value=extra)
    monkeypatch.setattr(research, "scoped_evidence", search)
    options = dict(scope=SimpleNamespace(primary_name="Demo"), runtime=object(), products=["p"], version="2")
    merged, report = await research.supplement(None, result=result, **options)
    assert [i.hit.evidence.evidence_key for i in merged.evidence] == ["a", "d", "b"]
    assert report["variant_hits"] == ["d", "b"]
    search.assert_awaited_once_with(None, query_text="outage nach change", limit=3, **options)
    search.side_effect = EvidenceRecordNotFoundError()
    fallback, report = await research.supplement(None, result=result, **options)
    assert fallback is result and report["variant"] == "unavailable"


@pytest.mark.parametrize("case", ["other", "missing", "spoof", "verified"])
async def test_references_only_resolve_original_in_same_workspace(monkeypatch, case):
    result = item("b", "other" if case == "other" else "w")
    if case == "spoof":
        result.hit.evidence.source_url = "https://tracker.example/browse/REF-13"
    search = AsyncMock(return_value=SimpleNamespace(evidence=[] if case == "missing" else [result]))
    monkeypatch.setattr(research, "scoped_evidence", search)
    options = dict(scope=object(), runtime=object(), products=["p"], version="v")
    link = await research.follow_reference(
        None, passages={"a": "OTHER-3\nPrevent REF-12 recurrence"}, titles={"a": ("w", "REF-1: Issue")}, **options
    )
    search.assert_awaited_once_with(None, query_text="REF-12", limit=4, **options)
    assert link.get("evidence_key") == ("b" if case == "verified" else None)


def test_review_separates_revisions_and_excludes_future_or_expired_recommendations():
    ctx = decision_context([
        ("a:1", "We decided to enable caching"),
        ("a:2", "### Update 2025-03-01\nNot supported"),
        ("b:1", "Not implemented. Valid through 2024-01-01"),
        ("c:1", "If storage is full, the writer fails immediately."),
    ], as_of=parse_day("2025-01-01"))
    assert ctx["review"]["read_first"] == ["c:1", "a:1"]
    assert ctx["review"]["compare_before_concluding"] == [["a:1", "a:2"]]


async def test_reference_lookup_fails_closed_and_does_not_follow_free_text(monkeypatch):
    search = AsyncMock(side_effect=EvidenceRecordNotFoundError())
    monkeypatch.setattr(research, "scoped_evidence", search)
    options = dict(scope=object(), runtime=object(), products=None, version=None)
    passages = {"a": "See REF-12 for details"}
    assert await research.follow_reference(
        None, passages=passages, titles={"a": ("w", "User guide")}, **options
    ) is None
    search.assert_not_called()
    link = await research.follow_reference(
        None, passages=passages, titles={"a": ("w", "REF-1: Report")}, **options
    )
    assert link == {"state": "unverified", "from_key": "a"}
    search.assert_awaited_once_with(None, query_text="REF-12", limit=4, **options)


async def test_single_result_requests_do_not_trigger_reformulation(monkeypatch):
    search = AsyncMock()
    monkeypatch.setattr(research, "scoped_evidence", search)
    result = ScopedRetrieval("Why did the migration fail", 1, (item("a"),))
    found, report = await research.supplement(
        None, scope=object(), runtime=object(), result=result, products=None, version=None
    )
    assert found is result and report is None
    search.assert_not_called()


def test_latest_dated_reason_precedes_undated_text_without_reclassifying_earlier_evidence():
    ctx = decision_context([
        ("a:1", "Because of a timeout"),
        ("a:2", "### Comment 2024-04-01\nBecause of memory pressure"),
        ("a:3", "### Comment 2024-05-01\nBecause of disk pressure"),
    ], as_of=parse_day("2024-04-30"))
    assert ctx["review"]["read_first"] == ["a:2"]
    assert len(ctx["signals"]) == 3


def test_adjacent_reason_of_top_hit_beats_recent_but_unrelated_comment():
    ctx = decision_context([
        ("a:2", "setting=5"),
        ("b:1", "### Update 2026-02-01\nBecause of a different issue"),
        ("c:1", "Other text"),
        ("d:1", "We decided to postpone"),
        ("a:1", "Because the buffer was too small"),
    ])
    assert ctx["review"]["read_first"] == ["a:1"]
    assert any(s["evidence_key"] == "d:1" for s in ctx["signals"])
