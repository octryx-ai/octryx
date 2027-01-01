"""Scope checks compare an answer with what the opened passages actually support."""

import pytest

from octryx_claude import answer_quality as qa

KEY = "a" * 32 + ":7"
SAME_DOCUMENT = "a" * 32 + ":9"
OTHER = "b" * 32 + ":2"
SCOPES = {"rollout_scope", "interval_scope", "measure_scope", "causal_scope"}

MANUAL = "The setting was changed manually on one node. The rollout to all nodes is planned."
INTERVAL = "The queue metric is sampled every 5 minutes. The import job starts after approval."
FIELDS = "Field `alpha` was empty in 42 % of cases. Field `beta` was not measured."
CAUSE = "A comment attributes the errors to the change. The causal chain is not proven."


def _read(text, key=KEY):
    return qa.facts({"state": "ok", "passage_keys": [key], "text": text}, reading=True, salt="s")


def _search(text, key=OTHER):
    return qa.facts({"state": "ok", "evidence": [{"evidence_key": key, "excerpt": text}]}, reading=False, salt="s")


def _scopes(answer, *records):
    return set(qa.findings(answer, list(records), {}, "s")) & SCOPES


@pytest.mark.parametrize(("source", "answer", "expected"), [
    (MANUAL, "According to the report, the setting was rolled out to all nodes.", {"rollout_scope"}),
    (MANUAL, "Laut Bericht wurde die Einstellung ausgerollt.", {"rollout_scope"}),
    (MANUAL, "According to the report, one node was changed manually. The rollout is planned.", set()),
    (MANUAL, "The report does not say that it was rolled out.", set()),
    (MANUAL, "Was it rolled out?", set()),
    (MANUAL + " The rollout was completed later.", "According to the report, it was rolled out.", set()),
    ("Der Wert wurde manuell angepasst. Der Rollout ist geplant.", "Laut Bericht ist es ausgerollt.",
     {"rollout_scope"}),
    (INTERVAL, "The import job runs every 5 minutes.", {"interval_scope"}),
    (INTERVAL, "Der Importjob läuft alle 300 Sekunden.", {"interval_scope"}),
    (INTERVAL, "The queue metric is sampled every 5 minutes.", set()),
    (INTERVAL, "The import job does not run every 5 minutes.", set()),
    (INTERVAL, "The import job runs every 10 minutes.", set()),
    (INTERVAL + " The import job runs every 5 minutes.", "The import job runs every 5 minutes.", set()),
    (FIELDS, "Field `beta` was empty in 42 % of cases.", {"measure_scope"}),
    (FIELDS, "All fields were empty in 42 percent of cases.", {"measure_scope"}),
    (FIELDS, "Field `alpha` was empty in 42 % of cases.", set()),
    (FIELDS, "The 42 % were not measured for `beta`.", set()),
    (FIELDS, "In 42 % of cases the value was empty.", set()),
    ("Fields `alpha` and `beta` were empty in 42 % of cases.", "`beta` was empty in 42 % of cases.", set()),
    (CAUSE, "The change caused the errors.", {"causal_scope"}),
    (CAUSE, "Laut Kommentar führte die Änderung zu Fehlern.", {"causal_scope"}),
    (CAUSE, "A comment says the change caused the errors. The causal chain is not proven.", set()),
    (CAUSE, "The change may have caused the errors.", set()),
    (CAUSE + " The root cause was later confirmed.", "The change caused the errors.", set()),
    ("The change caused the errors.", "The change caused the errors.", set()),
])
def test_answer_stays_within_the_scope_of_the_source(source, answer, expected):
    assert _scopes(f"{answer} {KEY}", _read(source)) == expected
    assert _scopes(answer, _read(source)) == expected


def test_passages_from_uncited_documents_raise_no_concern():
    answer = f"The change caused the errors. {OTHER}"
    assert _scopes(answer, _read(CAUSE), _read("Unrelated.", OTHER)) == set()
    assert _scopes(answer, _read(CAUSE, OTHER)) == {"causal_scope"}


def test_search_hits_can_excuse_but_never_raise_a_concern():
    answer = f"The import job runs every 5 minutes. {KEY}"
    assert _scopes(answer, _read(INTERVAL)) == {"interval_scope"}
    assert _scopes(answer, _read(INTERVAL), _search("The import job runs every 5 minutes.")) == set()
    assert _scopes("The import job runs every 5 minutes.", _search(INTERVAL)) == set()


def test_oversized_source_disables_scope_checks():
    source = CAUSE + " x" * qa._MAX_TEXT
    assert qa.scope(source, "s") == {"dense": True}
    assert _scopes("The change caused the errors.", _read(source)) == set()


def test_conclusion_cites_an_opened_passage_or_context_of_the_same_document():
    record = qa.facts({
        "passage_keys": [KEY],
        "decision_context": {"signals": [{"evidence_key": SAME_DOCUMENT}, {"evidence_key": OTHER}]},
    }, reading=True, salt="s")
    assert record["opened"] == [KEY, SAME_DOCUMENT]
    assert qa.findings(OTHER, [record], {}, "s") == ["decisive_key"]
    for answer in (KEY, SAME_DOCUMENT, f"{KEY} {OTHER}", "No key cited"):
        assert qa.findings(answer, [record], {}, "s") == []
    assert qa.findings(OTHER, [_search("Hit")], {}, "s") == []


def test_feedback_is_specific_bounded_and_never_discards_the_answer(tmp_path):
    qa.observe(tmp_path, {"prompt_id": tmp_path.name, "hook_event_name": "PostToolUse",
                          "tool_name": "mcp__octryx_knowledge__knowledge_read",
                          "tool_response": {"state": "ok", "passage_keys": [KEY], "text": CAUSE + " " + FIELDS}})
    stored = "".join(path.read_text() for path in tmp_path.iterdir())
    assert not any(word in stored for word in ("alpha", "beta", "comment", "42 %"))
    answer = f"The change caused the errors. {KEY}"
    result = {"result_text": answer}
    feedback = qa.check_job(tmp_path, result)
    assert qa._RULES["causal_scope"] in feedback
    assert qa._RULES["measure_scope"] not in feedback and "caused the errors" not in feedback
    assert qa.check_job(tmp_path, result) is None
    assert result == {"result_text": answer}
    assert qa.read_json(next(tmp_path.glob("quality-verdict-*")))["state"] == "warning"


def test_scope_guidance_is_only_added_to_requested_short_research():
    assert qa._SCOPE in qa.guide_job("Answer briefly with knowledge_read")
    assert qa.guide_job("Explain knowledge_read") == "Explain knowledge_read"


def test_table_intervals_follow_their_headers():
    record = _read("||Check||Execution load||\n|60 seconds|every 2 minutes|")
    assert "interval_scope" in qa.findings(f"Das System lädt einmal pro Minute. {KEY}", [record], {}, "s")
    assert "interval_scope" not in qa.findings(f"Das System lädt alle 2 Minuten. {KEY}", [record], {}, "s")
    unrelated = _read("|First|Second|\n|60 seconds|every 2 minutes|")
    assert "interval_scope" not in qa.findings(f"Das System lädt einmal pro Minute. {KEY}", [unrelated], {}, "s")


def test_documented_setting_is_distinct_from_its_justification():
    record = _read("capacity: 48Mi")
    for answer in ("Der Wert 48Mi selbst ist nicht belegt.", "The setting 48Mi is undocumented."):
        assert "setting_scope" in qa.findings(f"{answer} {KEY}", [record], {}, "s")
    for answer in ("Warum genau 48Mi gewählt wurde, ist nicht belegt.", "The setting 96Mi is undocumented."):
        assert "setting_scope" not in qa.findings(f"{answer} {KEY}", [record], {}, "s")
    assert "48Mi" not in str(record)


def test_unread_explanations_require_the_same_revision_and_an_explicit_gap():
    hit = _search("This default is used because older clients cannot parse the new format.", SAME_DOCUMENT)
    records = [hit, _read("The option is enabled.", KEY)]
    denial = f"Eine Begründung fehlt. {KEY}"
    assert "unread_reason" in qa.findings(denial, records, {}, "s")
    assert "unread_reason" not in qa.findings(f"The option is enabled. {KEY}", records, {}, "s")
    assert "unread_reason" not in qa.findings(denial, records + [_read("Other", SAME_DOCUMENT)], {}, "s")
    assert "unread_reason" not in qa.findings(f"No explanation given. {OTHER}", records, {}, "s")


def test_why_question_checks_earlier_reason_even_without_a_denial(tmp_path):
    qa.instructions(tmp_path, "Warum? Use knowledge_read", "turn")
    flags = qa.read_json(tmp_path / "quality-request-turn.json")
    hit = _search("The format changed because existing readers could not parse it.", KEY)
    report = _read("The change is in place.", SAME_DOCUMENT)
    report["reports"] = {SAME_DOCUMENT: "2026-01-01"}
    answer = f"According to the report on 2026-01-01, the format changed. {SAME_DOCUMENT}"
    assert qa.findings(answer, [hit, report], flags, "s") == ["unread_reason"]
    assert qa.findings(answer, [hit, report], {}, "s") == []
    assert qa.findings(answer, [hit, report, _read("The underlying reason", KEY)], flags, "s") == []


def test_consequence_review_requires_opened_relevant_evidence():
    detail = "Without a lease the task could run twice."
    answer = f"The worker uses a lease {KEY}."
    flags = {"why": True, "consequence": True}

    def check(reply, *records):
        return "consequence_omitted" in qa.findings(reply, list(records), flags, "s")

    assert check(answer, _read(detail))
    assert not check(answer, _read("A lease."), _search(detail))
    assert not check(answer, _read(detail, OTHER))
    assert not check(answer + " It prevents duplicate work.", _read(detail))
    assert not check(answer + " Ohne Sperre könnte der Auftrag zweimal laufen.", _read(detail))


def test_conditional_claims_need_support_but_are_not_live_status():
    assert qa._consequential("Without a lease the job could run twice.")
    assert not qa._consequential("It is unknown whether the job could run twice without a lease.")
    assert not qa._unattributed_status("If the feature is enabled, the job would run twice.")
    assert qa._unattributed_status("The feature is enabled.")
    assert _scopes("The change caused errors because requests could not be parsed.", _read(CAUSE))
    assert not _scopes("The change never caused errors.", _read(CAUSE))


def test_inference_with_an_explicit_effect_is_not_an_omission():
    data = [_read("Without a lease the job could run twice.")]
    for phrase in ["Inferenz: Der Auftrag startet doppelt.", "Inference: The job runs twice."]:
        assert "consequence_omitted" not in qa.findings(f"{phrase} {KEY}", data, {"consequence": True}, "s")
        assert qa._consequential(phrase)
    assert "consequence_omitted" in qa.findings(f"Inference: {KEY}", data, {"consequence": True}, "s")


def test_exclusive_action_does_not_imply_exclusive_location():
    source = "Every site carries the same records. Each record is edited at exactly one site."
    for claim in ["The records exist only at the main site.", "Die Daten liegen nur am Hauptstandort."]:
        assert "exclusive_scope" in qa.findings(f"{claim} {KEY}", [_read(source)], {}, "s")
        assert "exclusive_scope" not in qa.findings(f"{claim} {KEY}", [_read(source, OTHER)], {}, "s")
    for claim in ["The records are edited only at the main site.", "Die Daten liegen überall vor."]:
        assert "exclusive_scope" not in qa.findings(f"{claim} {KEY}", [_read(source)], {}, "s")


def test_location_scope_keeps_negation_local_and_skips_inline_code():
    source = "Every site carries the same records. Each record is edited at exactly one site."
    path = "example/" * 14
    answer = f"Die Einträge liegen laut Text, etwa `{path}`, nur am Hauptstandort und werden nie exportiert. {KEY}"
    assert "exclusive_scope" in qa.findings(answer, [_read(source)], {}, "s")
    assert "exclusive_scope" not in qa.findings(answer.replace("nur am", "nicht nur am"), [_read(source)], {}, "s")
