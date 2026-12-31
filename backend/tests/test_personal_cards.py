"""The order of personal cards and which card of a run or Work item is kept."""

from __future__ import annotations

from app.services.attention.personal_cards import card, decision_key, deduplicated, priority


def _card(key: str, kind: str, **values) -> dict:
    return card(key, kind, key, href="/chat?x=1", **values)


def test_a_date_only_deadline_follows_timed_ones_of_the_same_day():
    timed = _card("a", "decision", due="2026-12-30T18:00:00+00:00")
    whole_day = _card("b", "decision", due="2026-12-30")
    undated = _card("c", "decision")
    assert sorted([undated, whole_day, timed], key=priority) == [timed, whole_day, undated]
    assert decision_key(undated) == "~|c"


def test_the_decision_replaces_other_cards_of_its_run_and_item():
    entries = [(_card("task", "task", reason="overdue"), None, "item"), (_card("run", "running"), "run", "item"),
               (_card("question", "decision"), "run", "item")]
    assert [kept["id"] for kept in deduplicated(entries)] == ["question"]


def test_two_decisions_on_one_item_both_show():
    entries = [(_card("one", "decision"), "run-1", "item"), (_card("two", "decision"), "run-2", "item")]
    assert [kept["id"] for kept in deduplicated(entries)] == ["one", "two"]


def test_cards_without_run_or_item_never_replace_each_other():
    entries = [(_card("one", "paused"), None, None), (_card("two", "paused"), None, None)]
    assert len(deduplicated(entries)) == 2


def test_a_card_without_a_title_uses_its_ticket():
    assert card("a", "running", None, href="", ticket="PP-1")["title"] == "PP-1"
    assert card("a", "running", None, href="")["title"] == "Untitled"
