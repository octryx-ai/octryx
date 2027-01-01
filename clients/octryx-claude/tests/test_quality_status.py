"""Attributing a negative implementation claim does not replace a cited record that states it."""

import pytest

from octryx_claude import answer_quality as qa

KEY = "a" * 32 + ":7"
SAME_DOCUMENT = "a" * 32 + ":9"
OTHER = "b" * 32 + ":2"
ISSUE = "nonimplementation_claim"

LIMITS_DE = "Der Export ist nicht möglich. Das Format wird nicht unterstützt. Das Ticket ist geschlossen."
LIMITS_EN = "The export is not possible. The format is not supported. The ticket is closed."
CLAIM = "Stand 2026-12-28: Der Plan ist laut Bericht nicht umgesetzt."


def _read(text, key=KEY):
    return qa.facts({"state": "ok", "passage_keys": [key], "text": text}, reading=True, salt="s")


def _search(text, key=OTHER):
    return qa.facts({"state": "ok", "evidence": [{"evidence_key": key, "excerpt": text}]}, reading=False, salt="s")


def _flagged(answer, *records):
    return ISSUE in qa.findings(answer, list(records), {}, "s")


@pytest.mark.parametrize("answer", [
    CLAIM,
    "Der Plan ist **nicht** umgesetzt.",
    "Der Bericht besagt, dass der Plan noch nicht umgesetzt wurde.",
    "Laut Bericht ist keine Umsetzung erfolgt.",
    "According to the report, the plan was not implemented.",
    "The report states that the plan has not been deployed.",
    "The plan is reportedly unimplemented.",
])
@pytest.mark.parametrize("source", [LIMITS_DE, LIMITS_EN])
def test_definitive_negative_claim_needs_a_statement_in_the_source(answer, source):
    assert _flagged(f"{answer} {KEY}", _read(source))
    assert _flagged(answer, _read(source))


@pytest.mark.parametrize("answer", [
    "Der Plan ist laut Bericht nicht nachweislich umgesetzt.",
    "Der Plan ist nicht als umgesetzt belegt.",
    "Laut Bericht ist der Export nicht möglich. Die Umsetzung ist nicht belegt.",
    "Der Plan kann laut Bericht nicht umgesetzt werden.",
    "Der Plan ist vermutlich nicht umgesetzt.",
    "Es ist unklar, ob der Plan nicht umgesetzt wurde.",
    "Dass der Plan nicht umgesetzt ist, ist nicht belegt.",
    "Ist der Plan nicht umgesetzt?",
    "According to the report, the format is not supported. Implementation is not verified.",
    "The plan is not demonstrably implemented.",
    "The plan may not have been implemented.",
    "The report does not say that the plan was not implemented.",
    "The plan is not implemented in the reviewed files.",
    "According to the report, the option is not enabled.",
])
def test_hedges_limitations_and_open_questions_are_accepted(answer):
    assert not _flagged(f"{answer} {KEY}", _read(LIMITS_DE))


@pytest.mark.parametrize("source", [
    "Der Plan wurde nicht umgesetzt.", "Die Umsetzung steht noch aus.", "Der Vorschlag wurde verworfen.",
    "Der Plan konnte nicht umgesetzt werden.", "Keine der Maßnahmen wurde umgesetzt.",
    "Der Plan muss noch umgesetzt werden.", "The plan was not\nimplemented.", "The work has not been started.",
    "The change was reverted.", "The plan remains to be implemented.",
])
def test_affirmative_statement_in_the_cited_document_supports_the_claim(source):
    assert not _flagged(f"{CLAIM} {KEY}", _read(source))
    assert not _flagged(f"{CLAIM} {KEY}", _read(LIMITS_DE), _search(source, SAME_DOCUMENT))


@pytest.mark.parametrize("source", [
    "Der Plan kann nicht umgesetzt werden.", "Der Bericht zeigt, dass der Plan nicht umgesetzt werden kann.",
    "Es ist unklar, ob der Plan nicht umgesetzt wurde.", "Das alte Feld wurde entfernt.",
    "The plan cannot be implemented.", "The proposal was not rejected.", "The proposal may be rejected.",
    "No evidence of an implementation was found.", "Was the plan not implemented?",
])
def test_impossibility_and_missing_proof_do_not_support_the_claim(source):
    assert _flagged(f"{CLAIM} {KEY}", _read(source))


def test_only_the_documents_cited_for_the_claim_can_support_it():
    stated = "The other feature was not implemented."
    assert _flagged(f"{CLAIM} {KEY}", _read(LIMITS_DE), _read(stated, OTHER))
    assert _flagged(f"{CLAIM} {KEY}", _read(LIMITS_DE), _search(stated))
    assert not _flagged(f"{CLAIM} {KEY} {OTHER}", _read(LIMITS_DE), _read(stated, OTHER))
    separate = f"Der Plan ist nicht umgesetzt {KEY}. The other feature was not implemented {OTHER}."
    assert _flagged(separate, _read(LIMITS_DE), _read(stated, OTHER))
    assert not _flagged(separate, _read("Der Plan ist nicht umgesetzt."), _read(stated, OTHER))


def test_search_hits_and_oversized_sources_raise_no_concern():
    assert not _flagged(f"{CLAIM} {KEY}", _search(LIMITS_DE, KEY))
    assert not _flagged(f"{CLAIM} {KEY}", _read(LIMITS_DE + " x" * qa._MAX_TEXT))


def test_feedback_separates_impossibility_from_missing_proof_and_is_advisory(tmp_path):
    qa.observe(tmp_path, {"prompt_id": tmp_path.name, "hook_event_name": "PostToolUse",
                          "tool_name": "mcp__octryx_knowledge__knowledge_read",
                          "tool_response": {"state": "ok", "passage_keys": [KEY], "text": LIMITS_DE}})
    assert "Export" not in "".join(path.read_text() for path in tmp_path.iterdir())
    result = {"result_text": f"{CLAIM} {KEY}"}
    feedback = qa.check_job(tmp_path, result)
    assert qa._RULES[ISSUE] in feedback and CLAIM not in feedback
    assert "not possible" in feedback and "merely missing" in feedback
    assert qa.check_job(tmp_path, result) is None and "error" not in result
    verdict = qa.read_json(next(tmp_path.glob("quality-verdict-*")))
    assert verdict["state"] == "warning" and verdict["issues"] == [ISSUE]


def test_pending_feedback_is_not_pending_implementation():
    record = _read("The export format is not supported. Vendor feedback is pending.")
    assert _flagged(f"According to the report, the export was not implemented. {KEY}", record)


def test_short_date_keeps_attribution_but_not_across_sentences():
    records = [_read("Die Änderung ist laut Bericht live.")]
    assert "unattributed_status" not in qa.findings(f"Laut Bericht vom 22.12. ({KEY}) ist die Änderung live.",
                                                    records, {}, "s")
    assert "unattributed_status" in qa.findings(f"Der Bericht ist vom 22.12. Die Änderung ist live. {KEY}",
                                                records, {}, "s")


@pytest.mark.parametrize("limitation", [
    "Nicht live geprüft.",
    "Die Änderung wurde nicht live getestet.",
    "Not live verified.",
    "The update was not live tested.",
])
def test_live_check_limit_is_neither_a_negative_status_nor_evidence_for_one(limitation):
    assert not _flagged(limitation, _read(LIMITS_DE))
    assert _flagged(f"The update is not live. [{KEY}]", _read(limitation))


def test_live_check_limit_does_not_hide_another_status_in_the_same_sentence():
    assert _flagged("Nicht live geprüft und nicht ausgerollt.", _read(LIMITS_DE))
    assert _flagged("Die Änderung ist noch nicht live.", _read(LIMITS_DE))
