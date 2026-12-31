"""A reported measurement of one target does not show that nothing else was measured."""

import json

import pytest

from octryx_claude import answer_quality as qa
from octryx_claude.answer_quality_bounds import unbounded_absence

KEY = "a" * 32 + ":7"
OTHER = "b" * 32 + ":2"
ISSUE = "unbounded_absence"
SOURCE_DE = "Der Bericht nennt Messwerte für A."
SOURCE_EN = "The report lists measured values for A."
ONLY_DE = "Gemessen wurde nur A."
ONLY_EN = "Only A was measured."


def _read(text, key=KEY):
    return qa.facts({"state": "ok", "passage_keys": [key], "text": text}, reading=True, salt="s")


def _flagged(answer, *records):
    found = unbounded_absence(answer, list(records))
    assert (ISSUE in qa.findings(answer, list(records), {}, "s")) == found
    return found


@pytest.mark.parametrize("source", [SOURCE_DE, SOURCE_EN])
@pytest.mark.parametrize("answer", [
    ONLY_EN,
    "Only `A` was measured.",
    "Only A and B were measured.",
    "Only the latency of A was measured.",
    "In production, only A has been measured.",
    "According to the report, only A was measured.",
    "The passages read mention A, so only A was measured.",
    "Measurements exist only for A.",
    ONLY_DE,
    "Es wurde nur A gemessen.",
    "Nur A wurde gemessen.",
    "Im Test wurde lediglich A gemessen.",
    "Der Bericht zeigt, dass ausschließlich A gemessen wurde.",
    "Messwerte liegen nur für A vor.",
])
def test_exclusive_claim_needs_exclusive_evidence(answer, source):
    assert _flagged(f"{answer} {KEY}", _read(source))
    assert _flagged(answer, _read(source))


@pytest.mark.parametrize("answer", [ONLY_EN, ONLY_DE, "Nur A wurde gemessen.", "Measurements exist only for A."])
@pytest.mark.parametrize("source", [ONLY_EN, ONLY_DE, "Es wurde nur A gemessen.", "Messwerte gibt es nur für A."])
def test_explicit_exclusivity_supports_the_same_target(answer, source):
    assert not _flagged(f"{answer} {KEY}", _read(source))
    assert not _flagged(answer, _read(source))


@pytest.mark.parametrize("answer", [
    # Scoped to the opened report
    "In the report, only A was measured.",
    "In the passages read, only A was measured.",
    "Im Bericht wurde nur A gemessen.",
    "In dem geöffneten Bericht wurde nur A gemessen.",
    "The report lists measurements only for A.",
    "Der Bericht nennt Messwerte nur für A.",
    # Negated, refuted, open or planned
    "Not only A was measured.",
    "Nicht nur A wurde gemessen.",
    "Es wurde nicht nur A gemessen.",
    "Only A was not measured.",
    "Nur A wurde nicht gemessen.",
    "It is not true that only A was measured.",
    "Es stimmt nicht, dass nur A gemessen wurde.",
    "The report does not say that only A was measured.",
    "It is unclear whether only A was measured.",
    "Es ist unklar, ob nur A gemessen wurde.",
    "Vermutlich wurde nur A gemessen.",
    "Es soll nur A gemessen werden.",
    "Was only A measured?",
    "Wurde nur A gemessen?",
    # Amount, frequency or manner instead of a target
    "A was measured only once.",
    "Only two runs were measured.",
    "The only run was measured.",
    "A wurde nur selten gemessen.",
    "A wurde nur im Test gemessen.",
    "Es wurde nur ein Teil gemessen.",
    # No exclusivity
    "A was measured.",
    "A wurde gemessen.",
])
def test_scoped_negated_and_other_statements_are_accepted(answer):
    assert not _flagged(f"{answer} {KEY}", _read(SOURCE_DE))


@pytest.mark.parametrize(("answer", "source"), [
    (ONLY_EN, "Only B was measured."),
    (ONLY_DE, "Gemessen wurde nur B."),
    (ONLY_EN, "Only A and B were measured."),
    ("Only A and B were measured.", ONLY_EN),
    (ONLY_EN, "Only a cache was measured."),
    ("Only p95 was measured.", "Only p99 was measured."),
    ("Only C was measured.", "Only C++ was measured."),
    ("Only node-s was measured.", "Only node-e was measured."),
    (ONLY_EN, "Only A was measured in production."),
    (ONLY_DE, "Im Test wurde nur A gemessen."),
    ("Only the latency of A was measured.", "Only the latency of B was measured."),
    (ONLY_EN, "Not only A was measured."),
    (ONLY_DE, "Es ist unklar, ob nur A gemessen wurde."),
    (ONLY_EN, "No measurement exists for A."),
])
def test_unrelated_or_narrower_evidence_is_no_support(answer, source):
    assert _flagged(f"{answer} {KEY}", _read(source))


@pytest.mark.parametrize(("answer", "source"), [
    ("Only A and B were measured.", "Nur B und A wurden gemessen."),
    ("Only p95 was measured.", "Gemessen wurde nur p95."),
    ("Only IT was measured.", "Nur IT wurde gemessen."),
    ("Only the cache was measured.", "Es wurde nur der Cache gemessen."),
    ("In production, only A was measured.", "Only A was measured in production."),
])
def test_same_target_may_be_worded_differently(answer, source):
    assert not _flagged(f"{answer} {KEY}", _read(source))


def test_support_needs_the_cited_passage():
    records = [_read(SOURCE_DE), _read(ONLY_DE, OTHER)]
    assert _flagged(f"{ONLY_DE} {KEY}", *records)
    assert not _flagged(f"{ONLY_DE} {OTHER}", *records)


def test_records_keep_no_target_text():
    record = _read("Only the zebra was measured.")
    assert [row[:3] for row in record["absences"]] == [[KEY, "en", "exclusive"]]
    assert "zebra" not in json.dumps(record)


def test_long_lists_without_a_claim_are_accepted():
    answer = f"Es wurde {'nur Alpha Beta, ' * 2000}geplant. {KEY}"
    assert not unbounded_absence(answer, [_read(SOURCE_DE)])


@pytest.mark.parametrize("claim", [
    "We measured only A.", "They only measured A.", "The team measured only A.",
    "Wir haben nur A gemessen.", "Das Team maß nur A.", "Wir massen nur A.",
])
def test_active_measurement_scope(claim):
    assert _flagged(f"{claim} {KEY}", _read(SOURCE_EN))
    assert not _flagged(f"{claim} {KEY}", _read(ONLY_EN))


@pytest.mark.parametrize("source", [
    "Initially, only A was measured.", "Zunächst wurde nur A gemessen.",
    "Only A was measured, but B was measured later.", "Nur A wurde gemessen, aber später auch B.",
])
def test_local_measurement_window_does_not_prove_global_exclusion(source):
    assert _flagged(f"{ONLY_EN} {KEY}", _read(source))


@pytest.mark.parametrize("answer", ["Only sample A was measured.", "Nur Teil B wurde gemessen.",
                                    "Nur node-s wurde gemessen."])
def test_named_target_is_not_a_quantity(answer):
    assert _flagged(f"{answer} {KEY}", _read(SOURCE_EN))


@pytest.mark.parametrize(("claim", "source"), [
    ("Only node-s was measured.", "Nur node-s wurde gemessen."),
    ("Only latency was measured.", "Es wurde nur die Latenz gemessen."),
    ("Only A was measured in production.", "In Produktion wurde nur A gemessen."),
])
def test_equivalent_measurement_terms(claim, source):
    assert not _flagged(f"{claim} {KEY}", _read(source))


def test_long_hyphenated_token_in_passage_does_not_hide_next_claim():
    record = _read("a-" * 50000 + ". Only A was measured.")
    assert not _flagged(f"{ONLY_EN} {KEY}", record)


@pytest.mark.parametrize("claim", [
    "Gemessen wurde nur bei Postleitzahlen.", "Es wurde nur für Adressen gemessen.",
    "Nur bei Adressen wurde gemessen.", "Measurements were taken only on addresses.",
    "We measured only for addresses.", "Only for addresses were measurements taken.",
])
def test_overstated_measurement_population(claim):
    assert _flagged(f"{claim} {KEY}", _read("The report gives results for addresses."))
    assert not _flagged(f"{claim} {KEY}", _read(claim))


@pytest.mark.parametrize("claim", [
    "Gemessen wurde nur bei Bedarf.", "Gemessen wurde nur bei hoher Last.",
    "Measurements were taken only on Mondays.", "Der gelesene Bericht nennt Messwerte nur für Adressen.",
])
def test_measurement_condition_is_not_a_population(claim):
    assert not _flagged(f"{claim} {KEY}", _read(SOURCE_DE))
