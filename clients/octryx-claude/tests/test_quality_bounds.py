"""Reading a limited source does not show that a measurement or ticket exists nowhere."""

import json

import pytest

from octryx_claude import answer_quality as qa
from octryx_claude.answer_quality_bounds import unbounded_absence

KEY = "a" * 32 + ":7"
SAME_DOCUMENT = "a" * 32 + ":9"
OTHER = "b" * 32 + ":2"
ISSUE = "unbounded_absence"
READ = "mcp__octryx_knowledge__knowledge_read"

PLAN = "The proposal describes a larger cache."
CLAIM_EN = "No measurement or ticket exists."
CLAIM_DE = "Es gibt keine Messung und kein Ticket."


def _read(text, key=KEY):
    return qa.facts({"state": "ok", "passage_keys": [key], "text": text}, reading=True, salt="s")


def _search(text, key=KEY):
    return qa.facts({"state": "ok", "evidence": [{"evidence_key": key, "excerpt": text}]}, reading=False, salt="s")


def _flagged(answer, *records):
    # The check and the review path have to agree.
    found = unbounded_absence(answer, list(records))
    assert (ISSUE in qa.findings(answer, list(records), {}, "s")) == found
    return found


@pytest.mark.parametrize("answer", [
    CLAIM_EN,
    "There is no ticket.",
    "There is currently no latency measurement for the cache.",
    "There is a plan but no ticket.",
    "There isn't any ticket for the cache.",
    "According to the report, there is no ticket.",
    "No measurement was ever performed.",
    "A measurement is missing.",
    "A ticket does not exist.",
    "There is no ticket in any document.",
    "The passages read mention no ticket, so no ticket exists.",
    "In the passages read there is a plan, but no ticket exists.",
    CLAIM_DE,
    "Für den Cache gibt es **keine** Messung.",
    "Es liegt weder eine Messung noch ein Ticket vor.",
    "Es wurde kein Lasttest durchgeführt.",
    "Der Bericht zeigt, dass kein Ticket existiert.",
    "Es fehlt eine Messung.",
    "Eine Messung fehlt.",
])
def test_global_absence_is_flagged_after_reading_a_limited_source(answer):
    assert _flagged(f"{answer} {KEY}", _read(PLAN))
    assert _flagged(answer, _read(PLAN))


@pytest.mark.parametrize("answer", [
    # Bounded to the material that was read
    "In den gelesenen Passagen fehlt eine Messung.",
    "In den gelesenen Passagen gibt es keine Messung und kein Ticket.",
    "Im Bericht gibt es keine Messung.",
    "Dem Bericht fehlt eine Messung.",
    "In the passages read, there is no ticket.",
    "There is no measurement in the sources I reviewed.",
    "No ticket exists as far as I know.",
    "The passages read contain no measurement.",
    # Unknown or hedged
    "It is unknown whether a ticket exists.",
    "It is unclear whether no ticket exists.",
    "There is probably no ticket.",
    "No measurement was found.",
    "There is no known ticket.",
    "There is no evidence that a ticket exists.",
    "Es ist unklar, ob es kein Ticket gibt.",
    "Vermutlich gibt es kein Ticket.",
    "Ob eine Messung existiert, ist nicht belegt.",
    # Questions
    "Is there no ticket?",
    "Gibt es keine Messung?",
    # Quoted or refuted
    'The comment says "no ticket exists".',
    "Der Kommentar lautet: „Es gibt kein Ticket.“",
    "> No ticket exists.",
    "It is wrong that no ticket exists.",
    "Contrary to the assumption that no ticket exists, one is linked.",
    "The report does not say that no ticket exists.",
    "Die Annahme, dass es kein Ticket gibt, ist widerlegt.",
    "No ticket exists. That is wrong.",
    # Other subjects
    "There is no test environment.",
    "There is no need for a ticket.",
    "The plan was not implemented.",
])
def test_bounded_open_and_reported_statements_are_accepted(answer):
    assert not _flagged(f"{answer} {KEY}", _read(PLAN))


@pytest.mark.parametrize("answer", [CLAIM_EN, CLAIM_DE])
@pytest.mark.parametrize("source", [
    "No measurement or ticket exists.",
    "There is no measurement. There is no ticket.",
    "Es gibt keine Messung und kein Ticket.",
])
def test_opened_cited_passage_supports_the_claim(answer, source):
    assert not _flagged(f"{answer} {KEY}", _read(source))
    assert not _flagged(answer, _read(source))


@pytest.mark.parametrize("source", [
    "There is no ticket.",
    "No measurement or ticket was found.",
    "It is unclear whether no measurement or ticket exists.",
    "In the reviewed documents there is no measurement and no ticket.",
    'A comment claims "no measurement or ticket exists".',
    "Is there no measurement or ticket?",
])
def test_partial_or_open_source_statements_do_not_support_the_claim(source):
    assert _flagged(f"{CLAIM_EN} {KEY}", _read(source))


def test_support_needs_the_cited_key_and_an_opened_passage():
    assert _flagged(f"{CLAIM_EN} {KEY}", _read(PLAN), _read(CLAIM_EN, OTHER))
    assert _flagged(f"{CLAIM_EN} {KEY}", _read(PLAN), _read(CLAIM_EN, SAME_DOCUMENT))
    assert _flagged(f"{CLAIM_EN} {KEY}", _read(PLAN), _search(CLAIM_EN))
    assert _flagged(f"{CLAIM_EN} {KEY}", _search(CLAIM_EN))
    assert not _flagged(f"{CLAIM_EN} {OTHER}", _read(PLAN), _read(CLAIM_EN, OTHER))
    separate = f"{CLAIM_EN} {KEY}\nThe cache is larger {OTHER}."
    assert _flagged(separate, _read(PLAN), _read(CLAIM_EN, OTHER))


def test_neighbouring_passages_of_one_read_are_told_apart():
    text = f"[{KEY}]\n{CLAIM_EN}\n[{SAME_DOCUMENT}]\n{PLAN}"
    record = qa.facts({"state": "ok", "passage_keys": [KEY, SAME_DOCUMENT], "text": text}, reading=True, salt="s")
    assert not _flagged(f"{CLAIM_EN} {KEY}", record)
    assert _flagged(f"{CLAIM_EN} {SAME_DOCUMENT}", record)


@pytest.mark.parametrize(("answer", "source"), [
    ("No measurement exists for the cache.", "No measurement exists for the queue."),
    ("There is no latency measurement.", "There is no throughput measurement."),
    ("Es gibt keine Messung für den Cache.", "Für die Queue gibt es keine Messung."),
    ("Es gibt keine Latenzmessung.", "Es gibt keine Lastmessung."),
])
def test_an_absence_about_another_subject_is_no_support(answer, source):
    assert _flagged(f"{answer} {KEY}", _read(source))
    assert not _flagged(f"{answer} {KEY}", _read(answer))


@pytest.mark.parametrize(("answer", "source"), [
    ("There is no measurement for the cache.", "No measurement exists for the cache."),
    ("Für den Cache gibt es keine Messung.", "Es gibt keine Messung des Caches."),
    ("Es gibt keine Messung für den Cache.", "No measurement exists for the cache."),
])
def test_the_same_subject_may_be_worded_differently(answer, source):
    assert not _flagged(f"{answer} {KEY}", _read(source))


def test_nothing_retrieved_and_oversized_sources_raise_no_concern():
    assert not unbounded_absence(CLAIM_EN, [])
    assert not _flagged(f"{CLAIM_EN} {KEY}", _read(PLAN + " x" * qa._MAX_TEXT))


def test_implementation_claims_stay_with_the_existing_rules():
    issues = qa.findings(f"According to the report, the plan was not implemented. {KEY}", [_read(PLAN)], {}, "s")
    assert "nonimplementation_claim" in issues and ISSUE not in issues
    issues = qa.findings(f"{CLAIM_EN} {KEY}", [_read(PLAN)], {}, "s")
    assert not {"nonimplementation_claim", "absence_inference"} & set(issues)


def test_records_keep_only_codes_and_salted_marks():
    record = _read("No measurement exists for the zebra.")
    assert [row[:3] for row in record["absences"]] == [[KEY, "en", "measurement"]]
    assert "zebra" not in json.dumps(record)
    other_turn = qa.facts({"state": "ok", "passage_keys": [KEY], "text": "No measurement exists for the zebra."},
                          reading=True, salt="t")
    assert record["absences"][0][3] != other_turn["absences"][0][3]


def test_feedback_is_advisory_and_repeats_no_text(tmp_path):
    qa.observe(tmp_path, {"prompt_id": tmp_path.name, "hook_event_name": "PostToolUse", "tool_name": READ,
                          "tool_response": {"state": "ok", "passage_keys": [KEY], "text": PLAN}})
    assert "proposal" not in "".join(path.read_text() for path in tmp_path.iterdir())
    result = {"result_text": f"{CLAIM_DE} {KEY}"}
    feedback = qa.check_job(tmp_path, result)
    assert feedback and qa._RULES[ISSUE] in feedback and CLAIM_DE not in feedback
    assert qa.check_job(tmp_path, result) is None and "error" not in result
    verdict = qa.read_json(next(tmp_path.glob("quality-verdict-*")))
    assert verdict["state"] == "warning" and ISSUE in verdict["issues"]


@pytest.mark.parametrize(("claim", "source"), [
    ("No ticket exists.", "No ticket exists for the queue."),
    ("No measurement exists for the cache.", "No measurement exists for the cache in production."),
    ("Es gibt kein Ticket für den Cache.", "No ticket exists for the queue."),
    ("Bei uns gibt es keine Tickets.", PLAN),
    ("Latency was never measured.", PLAN),
    ("Die Latenz wurde nie gemessen.", PLAN),
])
def test_claim_cannot_widen_evidence(claim, source):
    assert _flagged(f"{claim} {KEY}", _read(source))


@pytest.mark.parametrize("text", ["Latency was never measured.", "Die Latenz wurde nie gemessen."])
def test_measurement_absence_reported_as_a_verb(text):
    assert not _flagged(f"{text} {KEY}", _read(text))
