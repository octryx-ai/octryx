from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.services.content_fencing.knowledge import fence_knowledge_result
from app.services.knowledge.ledger.errors import EvidenceRecordNotFoundError
from app.services.knowledge.retrieval import decision_followup as follow
from app.services.knowledge.temporal.decision_evidence import decision_context, parse_day


def histories(*texts, cutoff=None):
    ctx = decision_context(texts, as_of=parse_day(cutoff))
    return ctx["chronology"]["histories"]


def test_decision_history_is_per_revision_and_uses_dates_not_search_order():
    first, second = histories(
        ("a:1", "### Note 2024-05-10\nApplied the fix"),
        ("b:1", "### Note 2024-06-01\nWe decided to wait"),
        ("a:2", "### Note 2024-02-12\nWe chose the old option"),
        ("a:3", "### Note 2024-05-11\nStill needs review"),
        ("a:4", "Acceptance criteria: must be implemented"),
    )
    assert first["latest_report_key"] == "a:1"
    assert first["qualification_key"] == "a:3"
    assert first["other_context_keys"] == ["a:4"]
    assert [r["evidence_key"] for r in first["events"]] == ["a:2", "a:1", "a:3"]
    assert second["latest_report_key"] == "b:1"


def test_unknown_order_same_day_and_negation():
    group, = histories(("a:1", "### A 2025-01-01\nImplemented X\nImplemented Y\nNever implemented Z"))
    assert group["same_day_reports"] and group["latest_report_key"] is None
    assert group["events"][1]["signals"] == ["limitation"]
    assert group["omitted_events"] == 0


@pytest.mark.parametrize("line", [
    "### A 2025-02-01\nImplemented X",
    "### A 2024-01-01\nImplemented X, valid through 2024-02-01",
    "### A 2024-01-01\nImplemented X, effective from 2025-02-01",
])
def test_excluded_report_cannot_be_recommended(line):
    group, = histories(("a:1", line), cutoff="2025-01-15")
    assert group["latest_report_key"] is None and not group["events"]
    assert group["excluded_keys"] == ["a:1"]


@pytest.mark.parametrize("case", ["allowed", "earlier", "cutoff", "other", "stale", "denied", "unrelated", "filtered"])
async def test_later_report_requires_same_scope_topic_and_current_read(monkeypatch, case):
    passages = {"a:1": "Encryption must be available", "a:2": "### A 2024-03-01\nEncryption not supported"}
    titles = dict.fromkeys(passages, ("library", "REF-123: API gateway"))
    cutoff = parse_day("2024-04-01" if case == "cutoff" else "2025-01-01")
    context = decision_context(passages.items(), as_of=cutoff)
    group = context["chronology"]["histories"][0]
    bound = SimpleNamespace(authorized=object(), products_for=lambda p: None if case == "filtered" else ("docs",))
    scope = SimpleNamespace(primary=SimpleNamespace(project_id="home"), source_for=lambda owner: bound)
    hit = SimpleNamespace(evidence_key="b:1", source_title="Encryption of files" if case == "unrelated" else "API encryption")
    search = AsyncMock(return_value=SimpleNamespace(evidence=[hit]))
    day = "2023-01-01" if case == "earlier" else "2024-08-01"
    read = SimpleNamespace(current=case != "stale", passages=[("b:2", f"### A {day}\nWe enabled encryption")])
    lookup = AsyncMock(return_value=("other" if case == "other" else "library", read))
    if case == "denied":
        lookup.side_effect = EvidenceRecordNotFoundError()
    monkeypatch.setattr(follow, "retrieve_workspace_evidence", search)
    monkeypatch.setattr(follow, "scoped_read", lookup)
    await follow.later_evidence(None, scope=scope, runtime=None, products=["docs"], version="2",
                                context=context, passages=passages, titles=titles, as_of=cutoff)
    if case == "filtered":
        search.assert_not_called()
    else:
        search.assert_awaited_once_with(None, runtime=None, authorized=bound.authorized, query_text="encryption api",
                                        products=["docs"], version="2", limit=32)
    if case == "allowed":
        assert group["compare_in_order"] == ["a:2", "b:2"]
        assert context["review"]["read_first"][:2] == ["b:2", "a:2"]
        fenced = fence_knowledge_result("knowledge_search", {"decision_context": context})
        event = fenced["decision_context"]["chronology"]["histories"][0]["related_later_evidence"][0]
        assert "<<<" in event["excerpt"]
    else:
        assert "related_later_evidence" not in group


@pytest.mark.parametrize("line", [
    "X hasn't been implemented",
    "X has not been fully implemented",
    "X will be implemented next quarter",
    "Noch nicht entschieden, ob X kommt",
])
def test_non_reports_never_become_latest(line):
    ctx = decision_context([("a:1", f"### A 2024-06-01\n{line}")])
    groups = (ctx or {}).get("chronology", {}).get("histories", [])
    assert all(g["latest_report_key"] is None for g in groups)


def test_report_with_obligation_stays_latest():
    group, = histories(
        ("a:1", "### A 2024-01-01\nImplemented v1"),
        ("a:2", "### B 2024-06-01\nWe deployed v2; clients must re-login"),
    )
    assert group["latest_report_key"] == "a:2"


@pytest.mark.parametrize("line", [
    "X no longer valid, valid through 2024-02-28",
    "Rolled back X",
])
def test_withdrawal_remains_visible(line):
    group, = histories(
        ("a:1", "### A 2024-01-01\nImplemented X"),
        ("a:2", f"### B 2024-03-01\n{line}"),
        cutoff="2025-01-01",
    )
    assert group["qualification_key"] == "a:2"


@pytest.mark.parametrize("ending", [
    "gültig von 2024-01-01 bis 2024-02-01",
    "valid until 2024-02-01",
    "\nValid through 2024-02-01",
])
def test_validity_end_prevents_later_recommendation(ending):
    group, = histories(("a:1", f"### A 2024-01-01\nImplemented X, {ending}"), cutoff="2024-02-02")
    assert group["latest_report_key"] is None


def test_effective_order_disagrees_with_recording_order():
    group, = histories(
        ("a:1", "### A 2024-01-01\nWe decided to use A, effective from 2024-09-01"),
        ("a:2", "### A 2024-03-01\nWe decided to use B, effective from 2024-03-01"),
        cutoff="2025-01-01",
    )
    assert group["date_order_conflict"] and group["latest_report_key"] is None
    assert len(group["events"]) == 2


def test_distant_withdrawal_and_dated_heading():
    group, = histories(("a:1", "### A 2024-01-01\nImplemented X " + "x" * 400 + " X no longer valid"))
    assert group["qualification_key"] == "a:1"
    header, = histories(("b:1", "### 2024-01-01 Superseded by Y"))
    assert header["qualification_key"] == "b:1"


@pytest.mark.parametrize("case", ["wrong_workspace", "stale", "denied"])
async def test_unverified_direct_hit_cannot_establish_latest(monkeypatch, case):
    from app.services.knowledge.retrieval import decision_context as module

    evidence = SimpleNamespace(evidence_key="a:2", revision_id="a", text="### A 2024-06-01\nImplemented X")
    item = SimpleNamespace(workspace_id="local", hit=SimpleNamespace(evidence=evidence))
    read = SimpleNamespace(current=case != "stale", passages=[])
    lookup = AsyncMock(return_value=("other" if case == "wrong_workspace" else "local", read))
    if case == "denied":
        lookup.side_effect = EvidenceRecordNotFoundError()
    monkeypatch.setattr(module, "scoped_read", lookup)
    assert await module.search_decisions(None, None, SimpleNamespace(evidence=[item]), None) is None


async def test_verified_direct_hit_retains_latest_and_its_evidence_key(monkeypatch):
    from app.services.knowledge.retrieval import decision_context as module

    evidence = SimpleNamespace(evidence_key="a:2", revision_id="a", text="### A 2024-06-01\nImplemented X")
    item = SimpleNamespace(workspace_id="local", hit=SimpleNamespace(evidence=evidence))
    read = SimpleNamespace(current=True, passages=[("a:2", evidence.text)])
    monkeypatch.setattr(module, "scoped_read", AsyncMock(return_value=("local", read)))
    context = await module.search_decisions(None, None, SimpleNamespace(evidence=[item]), None)
    assert context["chronology"]["histories"][0]["latest_report_key"] == "a:2"
