from datetime import date
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.services.content_fencing.knowledge import fence_knowledge_result
from app.services.knowledge.ledger.errors import EvidenceRecordNotFoundError, InvalidEvidenceRequestError
from app.services.knowledge.retrieval import decision_context as expansion
from app.services.knowledge.temporal.decision_evidence import decision_context, parse_day


@pytest.mark.parametrize("invalid", ["2025-02-29", "20250101", "2025-01-01T00:00", True, {}, 1])
def test_cutoff_is_a_strict_calendar_day(invalid):
    with pytest.raises(InvalidEvidenceRequestError):
        parse_day(invalid)


@pytest.mark.parametrize(("day", "expected"), [
    ("2025-01-01", "not_yet_effective"), ("2025-01-02", "within_stated_interval"),
    ("2025-01-31", "within_stated_interval"), ("2025-02-01", "expired"),
])
def test_only_explicit_interval_establishes_validity(day, expected):
    row = decision_context([("a:1", "Valid from 2025-01-02, valid through 2025-01-31")], as_of=parse_day(day))
    assert row["signals"][0]["validity"] == expected


def test_dated_comment_is_not_effective_date_or_proof_of_delivery():
    passages = [
        ("a:2", "Acceptance criteria: must be implemented by 2024-01-01"),
        ("a:3", "### Author, 2025-02-01T15:30:00Z\nNot yet implemented. Still needs review."),
    ]
    rows = decision_context(passages, as_of=date(2025, 1, 1))["signals"]
    assert rows[0]["recorded_after_cutoff"]
    assert rows[0]["recorded_on"] == "2025-02-01"
    assert rows[0]["validity"] == "unknown"
    assert rows[1]["signals"] == ["proposal"]
    assert "limitation" in rows[0]["signals"]
    assert all("implementation_report" not in r["signals"] for r in rows)
    assert decision_context([("a:1", "Status: closed")]) is None


def test_bounds_and_fencing():
    passages = [(f"key:{n}", f"We decided to postpone because of {n}") for n in range(20)]
    ctx = decision_context(passages)
    assert ctx["truncated"] and len(ctx["signals"]) == 8
    out = fence_knowledge_result("knowledge_search", {"decision_context": ctx})
    row = out["decision_context"]["signals"][0]
    assert "<<<" in row["excerpt"] and row["evidence_key"] == "key:0"


@pytest.mark.parametrize("case", ["denied", "stale", "other", "allowed"])
async def test_neighbours_recheck_visibility_and_workspace(monkeypatch, case):
    evidence = SimpleNamespace(evidence_key="a:2", revision_id="a", text="Setting = 12")
    item = SimpleNamespace(workspace_id="local", hit=SimpleNamespace(evidence=evidence))
    read = SimpleNamespace(current=case != "stale", passages=[("a:1", "Because of resource limits")])
    call = AsyncMock(return_value=("other" if case == "other" else "local", read))
    if case == "denied":
        call.side_effect = EvidenceRecordNotFoundError()
    monkeypatch.setattr(expansion, "scoped_read", call)
    result = await expansion.search_decisions(None, None, SimpleNamespace(evidence=[item, item]), None)
    assert bool(result) == (case == "allowed")
    call.assert_awaited_once()


def test_invalid_or_one_sided_dates_are_not_confirmation():
    for text in ("Valid from 2025-02-01", "Effective from 2025-02-30 because of a change"):
        result = decision_context([("a:2", text)], as_of=date(2025, 3, 1))
        assert result["signals"][0]["validity"] == "unknown"
    text = "Gültig ab 2025-03-01, gültig bis einschließlich 2025-02-15"
    assert decision_context([("a:1", text)])["signals"][0]["validity"] == "inconsistent"


def test_validity_outside_the_cited_excerpt_is_not_attributed():
    line = "Because of " + "x" * 320 + " valid through 2024-12-31"
    result = decision_context([("a:1", line)], as_of=date(2025, 1, 1))
    assert result["signals"][0]["valid_through"] is None


def test_localized_labels_are_not_rationales():
    assert decision_context([("a:1", "en: Action Reason\nde: Aktion Begründung")]) is None
    lines = "# The buffer is too small:\n# requests are lost.\nsize: 64"
    rows = decision_context([("a:1", lines)])["signals"]
    assert rows[0]["excerpt"].endswith("requests are lost.")


def test_a_single_table_does_not_crowd_out_a_second_passage():
    result = decision_context([("a:1", "We decided to move\nWe decided to switch"),
                               ("b:3", "Because of resource limits")], limit=2)
    assert {s["evidence_key"] for s in result["signals"]} == {"a:1", "b:3"}
