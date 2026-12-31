"""A decision that is asked about, doubted or left open is not a reported decision."""

from datetime import date

import pytest

from app.services.knowledge.temporal.decision_evidence import decision_context, mentions_withdrawal

OBSERVED = date(2026, 12, 25)


def _context(text):
    return decision_context([("a:1", text)], observed_on=OBSERVED)


def _roles(text):
    return {role for row in (_context(text) or {"signals": []})["signals"] for role in row["signals"]}


@pytest.mark.parametrize("text", [
    "Whether we decided to use the queue is unknown.",
    "Whether, after the review, we decided to use the queue is still unclear.",
    "It is not known if we decided to use the queue.",
    "There is no record that we decided to use the queue.",
    "We chose the queue?",
    "We chose the queue, right?",
    "Decision: should we use the queue?",
    "Perhaps we decided to use the queue.",
    "We may have decided to use the queue.",
    "It might be that we decided to use the queue.",
    "We decided to use the queue (unconfirmed).",
    "Ob wir uns entschieden haben, ist unklar.",
    "Es ist nicht bekannt, ob das beschlossen wurde.",
    "Wurde das so beschlossen?",
])
def test_an_unasserted_choice_is_open_and_never_a_decision(text):
    context = _context(text)
    assert "choice" not in _roles(text) and "open" in _roles(text)
    assert context["assessment"]["validity_state"] == "not_documented"
    assert context["assessment"]["chains"][0]["links"]["decision"] == {"state": "not_found"}


@pytest.mark.parametrize("text", [
    "We decided to use the queue.",
    "We decided whether to use the queue: yes.",
    "It is unclear why we chose the queue.",
    "Whether or not the broker scales, we decided to use the queue.",
    "Whether the broker scales is unknown, so we decided to use the queue.",
    "We discussed whether the broker scales and decided to use the queue.",
    "Should we use the broker? No. We decided to use the queue.",
    "We decided to use the queue, but should we also shard it?",
    "We decided to use the queue (is the broker faster?).",
    "We decided to use the queue (cost unknown).",
    "We decided to use the queue, and the budget holds (unconfirmed).",
    "We decided to use the queue because the broker might be slow.",
    "We decided to use https://example.invalid/queue?mode=fast for this.",
    "Wir haben uns für die Queue entschieden. Ist sie schnell genug?",
])
def test_doubt_about_something_else_keeps_the_decision(text):
    assert "choice" in _roles(text)
    assert _context(text)["assessment"]["validity_state"] == "undated"


def test_an_unknown_rollout_does_not_undo_the_decision_or_prove_delivery():
    text = "We decided to use the queue, but it is unknown whether it was deployed."
    links = _context(text)["assessment"]["chains"][0]["links"]
    assert links["decision"]["state"] == "undated"
    assert links["implementation"] == {"state": "not_found"}
    assert "open" in _roles(text)


@pytest.mark.parametrize(("text", "withdrawn"), [
    ("The decision was withdrawn.", True),
    ("Was the decision withdrawn?", False),
    ("It is unclear whether the decision was withdrawn.", False),
    ("The decision was withdrawn. Is a replacement planned?", True),
])
def test_only_a_stated_withdrawal_counts(text, withdrawn):
    assert mentions_withdrawal("a:1", text) is withdrawn


def test_a_question_establishes_neither_reason_effect_nor_dates():
    assert not {"reason", "effect"} & _roles("Is it because of memory?")
    assert not {"reason", "effect"} & _roles("Has the outage no longer occurred?")
    [row] = _context("Did we decide on it because it is valid from 2025-01-01?")["signals"]
    assert row["valid_from"] is None and row["date_state"] == "undated"


def test_the_question_mark_counts_beyond_the_cited_excerpt():
    assert "choice" not in _roles("We decided to use the queue " + "and more " * 60 + "?")
    assert "choice" in _roles("We decided to use the queue " + "and more " * 60 + ".")


def test_plain_questions_are_no_decision_evidence():
    assert _context("Which port does the queue use?") is None
