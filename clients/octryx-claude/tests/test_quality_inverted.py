"""Inverted word order states nonimplementation just as firmly and needs the same cited support."""

import pytest

from octryx_claude import answer_quality as qa

KEY = "a" * 32 + ":7"
ISSUE = "nonimplementation_claim"
LIMITS_DE = "Der Export ist nicht möglich. Das Format wird nicht unterstützt. Das Ticket ist geschlossen."
LIMITS_EN = "The export is not possible. The format is not supported. The ticket is closed."
AMBIGUOUS = ["Nachweislich umgesetzt ist er nicht.", "Demonstrably implemented it was not."]
DEFINITE = [
    "Umgesetzt wurde der Plan nicht.",
    "Umgesetzt ist er bislang nicht.",
    "Umgesetzt worden ist der Plan nie.",
    "Tatsächlich umgesetzt wurde der Plan nicht.",
    "Ausgerollt hat das Team die Änderung noch nicht.",
    "Umgesetzt wurde der Plan aber nicht, weil das Budget fehlte.",
    "Der Plan wurde geprüft, umgesetzt wurde er laut Bericht nicht.",
    "Implemented it was not.",
    "Implemented, it was not.",
    "Implemented it never was.",
    "Deployed the change wasn't.",
    "Rolled out the change has not been.",
    "According to the report, implemented the plan was not.",
    "The plan was reviewed, but implemented it was not.",
]


def _flagged(answer, source):
    record = qa.facts({"state": "ok", "passage_keys": [KEY], "text": source}, reading=True, salt="s")
    return ISSUE in qa.findings(answer, [record], {}, "s")


def _cite(answer):
    return f"{answer[:-1]} {KEY}{answer[-1]}"


@pytest.mark.parametrize("source", [LIMITS_DE, LIMITS_EN])
@pytest.mark.parametrize("answer", DEFINITE + AMBIGUOUS)
def test_inverted_claim_needs_a_statement_in_the_source(answer, source):
    assert _flagged(answer, source)
    assert _flagged(_cite(answer), source)
    assert _flagged(f"{answer} {KEY}", source)


@pytest.mark.parametrize("source", [
    "Der Plan wurde nicht umgesetzt.", "The plan was not implemented.",
    "Umgesetzt wurde der Plan nicht.", "Implemented it was not.",
])
@pytest.mark.parametrize("answer", DEFINITE + AMBIGUOUS)
def test_explicitly_reported_nonimplementation_supports_the_claim(answer, source):
    assert not _flagged(_cite(answer), source)


@pytest.mark.parametrize("source", DEFINITE)
def test_inverted_source_supports_a_claim_in_normal_order(source):
    assert not _flagged(f"Der Plan ist laut Bericht nicht umgesetzt {KEY}.", source)


@pytest.mark.parametrize("source", [
    *AMBIGUOUS,
    "Umgesetzt wurde der Plan vermutlich nicht.", "Umgesetzt wurde der Plan nicht?",
    "Umgesetzt werden kann der Plan nicht.", "Belegt ist die Umsetzung nicht.",
    "Implemented it probably was not.", "Implemented it cannot be.",
    "Whether it was implemented is not established.",
])
def test_ambiguous_or_open_source_does_not_support_the_claim(source):
    assert _flagged(f"Umgesetzt wurde der Plan nicht {KEY}.", source)
    assert _flagged(f"Implemented it was not {KEY}.", source)


@pytest.mark.parametrize("answer", [
    # Denied evidence
    "Eine Umsetzung ist nicht belegt.",
    "Belegt ist die Umsetzung nicht.",
    "Als umgesetzt belegt ist der Plan nicht.",
    "Umgesetzt ist der Plan nicht nachweislich.",
    "Whether it was implemented is not established.",
    "Established the implementation is not.",
    "That it was implemented is not documented.",
    # Uncertainty
    "Umgesetzt wurde der Plan vermutlich nicht.",
    "Ob der Plan umgesetzt wurde, ist nicht bekannt.",
    "Implemented it probably was not.",
    # Capability
    "Umgesetzt werden kann der Plan nicht.",
    "Implemented it cannot be.",
    "Implemented it could not be.",
    # Questions
    "Umgesetzt wurde der Plan nicht?",
    "Implemented it was not?",
    # Positive or narrower statements
    "Umgesetzt wurde der Plan.",
    "Umgesetzt wurde der Plan nicht vollständig.",
    "Umgesetzt wurde der Plan nicht nur im Test, sondern überall.",
    "Umgesetzt ist der Plan und getestet ist er nicht.",
    "Umgesetzt ist der Plan in den geprüften Dateien nicht.",
    "Implemented it was.",
    "Implemented it was not as planned.",
    "Implemented it was and tested it was not.",
    # The participle or place describes the subject
    "Drafts are editable, released versions are not.",
    "In staging the flag is on, in production it is not.",
    # Configuration
    "Aktiviert ist die Option nicht.",
    "Enabled the option is not.",
])
def test_open_narrower_and_positive_statements_are_accepted(answer):
    for source in (LIMITS_DE, LIMITS_EN):
        assert not _flagged(answer, source)
        assert not _flagged(_cite(answer), source)


@pytest.mark.parametrize(("claim", "stated"), [
    ("Das Problem ist nicht behoben", "Das Problem ist nicht behoben."),
    ("The issue is not fixed", "The issue is not fixed."),
])
def test_an_unfixed_issue_still_needs_its_own_statement(claim, stated):
    for source in ("Umgesetzt wurde der Plan nicht.", "Implemented it was not."):
        assert _flagged(f"{claim} {KEY}.", source)
    assert not _flagged(f"{claim} {KEY}.", stated)
