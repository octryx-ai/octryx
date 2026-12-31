"""Attribution is not verification, and missing evidence is not evidence of absence."""

import pytest

from octryx_claude import answer_quality as qa

KEY = "a" * 32 + ":7"
OTHER = "b" * 32 + ":2"
READ = "mcp__octryx_knowledge__knowledge_read"

INCIDENT = "The incident reports timeouts after the update."
TICKET = "The ticket attributes the timeouts to the update."
VORFALL = "Der Vorfall meldet Zeitüberschreitungen nach dem Update."
TICKET_DE = "Das Ticket führt die Zeitüberschreitungen auf das Update zurück."
PLAN = "The feature is described in a proposal."


def _read(text, key=KEY):
    return qa.facts({"state": "ok", "passage_keys": [key], "text": text}, reading=True, salt="s")


def _search(text, key=OTHER):
    return qa.facts({"state": "ok", "evidence": [{"evidence_key": key, "excerpt": text}]}, reading=False, salt="s")


def _has(issue, answer, *records):
    return issue in qa.findings(answer, list(records), {}, "s")


@pytest.mark.parametrize("answer", [
    "The update is the verified cause of the timeouts.",
    "The root cause has been confirmed.",
    "The ticket confirms that the update caused the timeouts.",
    "According to the ticket, the cause is **confirmed**.",
    "The update caused the timeouts.",
    "Das Update ist die nachgewiesene Ursache.",
    "Das Ticket bestätigt, dass das Update die Ursache war.",
    "Das Update verursachte die Zeitüberschreitungen.",
])
@pytest.mark.parametrize("sources", [(INCIDENT, TICKET), (VORFALL, TICKET_DE)])
def test_attributed_cause_is_not_a_verified_cause(answer, sources):
    records = [_read(sources[0]), _read(sources[1], OTHER)]
    assert _has("cause_attribution", f"{answer} {KEY} {OTHER}", *records)


@pytest.mark.parametrize("answer", [
    "The incident reports timeouts. The ticket attributes them to the update.",
    "The incident confirms the timeouts, and the ticket names the update as the cause.",
    "According to the ticket, the update caused the timeouts.",
    "The ticket says the update caused the timeouts.",
    "The ticket names the update, but the cause is not verified.",
    "The update may have caused the timeouts.",
    "The cause still needs to be confirmed.",
    "Is the update the verified cause?",
    "Laut Ticket verursachte das Update die Zeitüberschreitungen.",
    "Der Vorfall bestätigt die Symptome, das Ticket nennt eine Ursache.",
    "Die Ursache ist nicht bestätigt.",
])
def test_attributed_and_scoped_causes_are_accepted(answer):
    records = [_read(INCIDENT), _read(TICKET, OTHER)]
    assert not _has("cause_attribution", f"{answer} {KEY} {OTHER}", *records)


@pytest.mark.parametrize("proof", [
    "Tests confirmed that the update caused the timeouts.",
    "The root cause was verified.",
    "Die Ursache wurde im Test nachgewiesen.",
])
def test_recorded_verification_supports_a_verified_cause(proof):
    answer = f"The update is the verified cause of the timeouts. {KEY}"
    assert not _has("cause_attribution", answer, _read(f"{TICKET} {proof}"))
    assert not _has("cause_attribution", answer, _read(TICKET), _search(proof, KEY))
    assert _has("cause_attribution", answer, _read(TICKET), _search(proof))


def test_direct_causal_statement_supports_the_cause_but_not_its_verification():
    record = _read("The update caused the timeouts.")
    assert not _has("cause_attribution", f"The update caused the timeouts. {KEY}", record)
    assert _has("cause_attribution", f"The update is the verified cause. {KEY}", record)


def test_unrelated_confirmation_is_not_proof_and_uncited_sources_raise_nothing():
    answer = f"The update is the verified cause of the timeouts. {KEY}"
    assert _has("cause_attribution", answer, _read(f"{TICKET} The date was confirmed."))
    assert not _has("cause_attribution", answer, _read(INCIDENT), _read(TICKET, OTHER))


@pytest.mark.parametrize("answer", [
    "No evidence was found, so the feature was not implemented.",
    "No evidence of a rollout was found. The feature is **not** implemented.",
    "Inference: The feature was not implemented.",
    "The feature was never deployed because no record was found.",
    "The report does not mention a rollout, which means that the feature was not deployed.",
    "The missing evidence means that it hasn't been implemented.",
    "No rollout is documented. The sources contain a proposal. Therefore it was not deployed.",
    "Es wurde kein Nachweis gefunden, daher ist die Funktion nicht umgesetzt.",
    "Ein Nachweis fehlt. Die Funktion wurde nicht implementiert.",
    "Inferenz: Die Funktion ist nicht umgesetzt.",
    "Die Funktion ist nicht ausgerollt, weil kein Beleg vorliegt.",
])
def test_missing_evidence_does_not_show_nonimplementation(answer):
    assert _has("absence_inference", f"{answer} {KEY}", _read(PLAN))
    assert _has("absence_inference", answer, qa.facts({}, reading=False, salt="s"))


@pytest.mark.parametrize("answer", [
    "No evidence was found that the feature was implemented.",
    "The feature is not documented as implemented.",
    "Missing evidence does not mean that the feature was not implemented.",
    "Missing evidence does not prove the feature was not implemented.",
    "There is no evidence that the feature was not implemented.",
    "It is unclear whether the feature was not implemented.",
    "No evidence was found, so the feature may not have been implemented.",
    "No evidence was found. The function is not implemented in the reviewed files.",
    "The reason is not documented, but the report states that the feature was not implemented.",
    "No evidence was found. Was it not implemented?",
    "Die Umsetzung ist nicht belegt.",
    "Fehlende Nachweise bedeuten nicht, dass die Funktion nicht umgesetzt wurde.",
    "Es ist unklar, ob die Funktion nicht umgesetzt wurde.",
    "Laut Bericht ist die Funktion nicht umgesetzt.",
])
def test_open_attributed_and_scoped_negatives_are_accepted(answer):
    assert not _has("absence_inference", f"{answer} {KEY}", _read(PLAN))


@pytest.mark.parametrize("source", [
    "The feature was not implemented.", "The proposal was rejected.",
    "Die Funktion ist noch nicht umgesetzt.", "Die Änderung wurde zurückgerollt.",
])
def test_recorded_negative_state_supports_nonimplementation(source):
    answer = f"Inference: No rollout is documented, so the feature was not implemented. {KEY}"
    assert not _has("absence_inference", answer, _read(source))
    assert not _has("absence_inference", answer, _read(PLAN), _search(source))


def test_a_source_that_leaves_the_state_open_is_not_support():
    source = "Missing records do not prove that the feature was not implemented."
    assert _has("absence_inference", f"Inference: The feature was not implemented. {KEY}", _read(source))


SYMPTOMS_DE = "Der Incident beschreibt nur Symptome, ohne Ursache."
SYMPTOMS_EN = "The incident describes only symptoms, without a cause."


@pytest.mark.parametrize("answer", [
    f"Anlass laut Ticket war eine Verzögerung, die den Vorfall auslöste. {SYMPTOMS_DE}",
    f"Anlass laut Ticket war eine Verzögerung, die zum Vorfall führte. {SYMPTOMS_DE}",
    f"Anlass laut Ticket war eine Verzögerung, die den Vorfall ausgelöst hat. {SYMPTOMS_DE}",
    "Anlass laut Ticket war eine Verzögerung, die den Vorfall auslöste. Der Bericht nennt keine Ursache.",
    "Anlass laut Ticket war eine Verzögerung, die den Vorfall auslöste, während der Incident nur Symptome beschreibt.",
    f"The trigger according to the ticket was a delay that caused the incident. {SYMPTOMS_EN}",
    f"The trigger according to the ticket was a delay, which in turn triggered the incident. {SYMPTOMS_EN}",
    "The trigger according to the ticket was a delay that led to the incident. The report does not name a cause.",
])
@pytest.mark.parametrize("ticket", [TICKET, TICKET_DE, "The delay caused the incident."])
def test_attributing_the_trigger_does_not_cover_a_definitive_relative_clause(answer, ticket):
    records = [_read(INCIDENT), _read(ticket, OTHER)]
    assert _has("cause_attribution", f"{answer} {KEY} {OTHER}", *records)


@pytest.mark.parametrize("answer", [
    f"Laut Ticket war es eine Verzögerung, die den Vorfall auslöste. {SYMPTOMS_DE}",
    f"Anlass war eine Verzögerung, die laut Ticket den Vorfall auslöste. {SYMPTOMS_DE}",
    f"Anlass war eine Verzögerung, die den Vorfall auslöste, so das Ticket. {SYMPTOMS_DE}",
    f"Das Ticket nennt eine Verzögerung, die den Vorfall auslöste. {SYMPTOMS_DE}",
    f"Anlass laut Ticket war eine Verzögerung, die den Vorfall ausgelöst haben soll. {SYMPTOMS_DE}",
    f"Anlass laut Ticket war eine Verzögerung, die den Vorfall nicht auslöste. {SYMPTOMS_DE}",
    f"According to the ticket, it was a delay that caused the incident. {SYMPTOMS_EN}",
    f"The trigger was a delay that, according to the ticket, caused the incident. {SYMPTOMS_EN}",
    f"The trigger was a delay that caused the incident, according to the ticket. {SYMPTOMS_EN}",
    f"The ticket describes a delay that caused the incident. {SYMPTOMS_EN}",
    f"The trigger according to the ticket was a delay that may have caused the incident. {SYMPTOMS_EN}",
    "Anlass laut Ticket war eine Verzögerung, die den Vorfall auslöste.",
])
def test_attributed_relative_causes_are_accepted(answer):
    records = [_read(INCIDENT), _read(TICKET, OTHER)]
    assert not _has("cause_attribution", f"{answer} {KEY} {OTHER}", *records)


def test_recorded_verification_supports_a_definitive_relative_clause():
    answer = f"The trigger according to the ticket was a delay that caused the incident. {SYMPTOMS_EN} {KEY}"
    assert not _has("cause_attribution", answer, _read("Tests confirmed that the delay caused the incident."))


@pytest.mark.parametrize("answer", [
    "Inferenz: Der Plan gilt damit als nicht umgesetzt.",
    "Kein Rollout ist dokumentiert. Es gibt einen Vorschlag. Der Plan gilt damit als nicht umgesetzt.",
    "Inference: The plan therefore counts as not implemented.",
])
@pytest.mark.parametrize("source", [
    PLAN, "The old option will be removed. The cache can be disabled.", "Die alte Option soll entfernt werden.",
])
def test_planned_removal_does_not_support_nonimplementation(answer, source):
    assert _has("absence_inference", f"{answer} {KEY}", _read(source))
    assert _has("unattributed_status", f"{answer} {KEY}", _read(source))


@pytest.mark.parametrize("answer", [
    "Inferenz: Der Plan gilt damit als nicht nachweislich umgesetzt.",
    "Der Plan gilt nicht als nachweislich umgesetzt.",
    "Inference: The plan therefore counts as not demonstrably implemented.",
    "The plan is not verifiably implemented.",
])
def test_unverified_implementation_is_accepted(answer):
    for issue in ("absence_inference", "unattributed_status"):
        assert not _has(issue, f"{answer} {KEY}", _read(PLAN))


def test_completed_reversal_supports_nonimplementation():
    answer = f"Inferenz: Der Plan gilt damit als nicht umgesetzt. {KEY}"
    for source in ("The change had to be reverted.", "The proposed change was rejected.", "Die Umsetzung steht aus."):
        assert not _has("absence_inference", answer, _read(source))


@pytest.mark.parametrize(("issue", "answer"), [
    ("cause_attribution", "The update is the verified cause of the timeouts."),
    ("absence_inference", "Inference: According to the report, the feature was not implemented."),
])
def test_feedback_is_advisory_and_repeats_no_text(tmp_path, issue, answer):
    qa.observe(tmp_path, {"prompt_id": tmp_path.name, "hook_event_name": "PostToolUse", "tool_name": READ,
                          "tool_response": {"state": "ok", "passage_keys": [KEY], "text": TICKET}})
    assert "timeouts" not in "".join(path.read_text() for path in tmp_path.iterdir())
    result = {"result_text": f"{answer} {KEY}"}
    feedback = qa.check_job(tmp_path, result)
    assert qa._RULES[issue] in feedback and answer not in feedback
    assert qa.check_job(tmp_path, result) is None and "error" not in result
    assert qa.read_json(next(tmp_path.glob("quality-verdict-*")))["state"] == "warning"


def test_symptoms_do_not_support_an_attributed_cause():
    source = _read("The report lists only symptoms. The reason remains unknown.")
    assert _has("cause_attribution", f"According to the report the update caused the delay. {KEY}", source)
    assert not _has("cause_attribution", f"The report lists only symptoms. {KEY}", source)
