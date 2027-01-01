"""A live workaround and a planned remedy do not show that the underlying issue is not fixed."""

from __future__ import annotations

import re

import pytest

from octryx_claude import answer_quality as qa

KEY = "a" * 32 + ":7"
OTHER = "b" * 32 + ":2"
ISSUE = "nonimplementation_claim"
PROMPT_EN = "Answer briefly with evidence keys and knowledge_read."
PROMPT_DE = "Antworte knapp mit Belegschlüsseln und knowledge_read."

SOURCE_EN = ("The workaround is live on two nodes. The rollout to the remaining nodes is planned. "
             "A definitive fix is planned for the next release.")
SOURCE_DE = ("Der Workaround ist auf zwei Knoten live. Die Ausrollung auf die übrigen Knoten ist geplant. "
             "Eine endgültige Behebung ist für die nächste Version vorgesehen.")
STATED_EN = "The underlying issue is not fixed."
STATED_DE = "Das eigentliche Problem ist noch nicht behoben."

UNSUPPORTED_EN = f"According to the report, the workaround is live on two nodes and the issue is not fixed {KEY}."
UNSUPPORTED_DE = f"Laut Bericht ist der Workaround auf zwei Knoten live, das Problem ist aber nicht behoben {KEY}."
CAUTIOUS_EN = (f"According to the report, the workaround is live on two nodes {KEY}. "
               f"The rollout to the remaining nodes and a definitive fix are planned {KEY}. "
               "The current remedy status is not verified.")
CAUTIOUS_DE = (f"Laut Bericht ist der Workaround auf zwei Knoten live {KEY}. "
               f"Die Ausrollung auf die übrigen Knoten und die endgültige Behebung sind geplant {KEY}. "
               "Der aktuelle Stand der Behebung ist nicht belegt.")

LANGUAGES = [
    pytest.param(PROMPT_EN, SOURCE_EN, UNSUPPORTED_EN, CAUTIOUS_EN, id="en"),
    pytest.param(PROMPT_DE, SOURCE_DE, UNSUPPORTED_DE, CAUTIOUS_DE, id="de"),
]
# The ideas have to appear together and in this order. The exact sentences may change.
DISTINCTION = re.compile(
    r"\bworkaround\b.{0,200}\bplanned\b.{0,200}\bnot fixed\b.{0,200}\bunverified\b", re.I | re.S)
EXCEPTION = re.compile(r"\bunless a cited passage\b.{0,80}\bexplicitly\b", re.I | re.S)


def _start(folder, prompt, *sources, managed=True):
    if managed:
        (folder / "quality-job").touch()
    qa.instructions(folder, prompt, qa._turn({"prompt_id": folder.name}))
    for key, text in sources:
        qa.observe(folder, {"prompt_id": folder.name, "hook_event_name": "PostToolUse",
                            "tool_name": "mcp__octryx-knowledge__knowledge_read",
                            "tool_response": {"state": "ok", "passage_keys": [key], "text": text}})


def _stop(folder, answer, managed=True):
    # Returns the correction, or None if the answer is accepted unchanged.
    if managed:
        result = {"result_text": answer}
        correction = qa.check_job(folder, result)
        assert result == {"result_text": answer}
        return correction
    decision = qa.review(folder, {"prompt_id": folder.name, "hook_event_name": "Stop",
                                  "last_assistant_message": answer})
    return decision and decision["reason"]


def _verdict(folder):
    verdict = qa.read_json(next(folder.glob("quality-verdict-*")))
    return verdict["state"], verdict["issues"]


@pytest.mark.parametrize("managed", [False, True])
@pytest.mark.parametrize(("prompt", "source", "unsupported", "cautious"), LANGUAGES)
def test_unsupported_negative_is_corrected_to_a_cautious_account(
        tmp_path, managed, prompt, source, unsupported, cautious):
    _start(tmp_path, prompt, (KEY, source), managed=managed)
    correction = _stop(tmp_path, unsupported, managed)
    assert _verdict(tmp_path) == ("revise", [ISSUE])
    assert qa._RULES[ISSUE] in correction and unsupported not in correction
    assert len(DISTINCTION.findall(correction)) == 1
    assert _stop(tmp_path, cautious, managed) is None
    assert _verdict(tmp_path) == ("checked", [])


@pytest.mark.parametrize(("prompt", "source", "unsupported", "cautious"), LANGUAGES)
def test_cautious_positive_account_is_accepted_at_once(tmp_path, prompt, source, unsupported, cautious):
    _start(tmp_path, prompt, (KEY, source))
    assert _stop(tmp_path, cautious) is None
    assert _verdict(tmp_path) == ("checked", [])


@pytest.mark.parametrize(("source", "answer"), [
    (SOURCE_EN, f"According to the report, a definitive fix is planned, so the issue has not been fixed {KEY}."),
    (SOURCE_DE, f"Laut Bericht ist die Behebung geplant, das Problem ist also noch nicht behoben {KEY}."),
])
def test_planned_remedy_alone_does_not_support_the_negative(tmp_path, source, answer):
    _start(tmp_path, PROMPT_EN, (KEY, source))
    assert _stop(tmp_path, answer)
    assert _verdict(tmp_path) == ("revise", [ISSUE])


@pytest.mark.parametrize(("prompt", "source", "answer"), [
    (PROMPT_EN, f"{SOURCE_EN} {STATED_EN}", UNSUPPORTED_EN),
    (PROMPT_DE, f"{SOURCE_DE} {STATED_DE}", UNSUPPORTED_DE),
])
def test_explicitly_reported_nonimplementation_is_accepted(tmp_path, prompt, source, answer):
    _start(tmp_path, prompt, (KEY, source))
    assert _stop(tmp_path, answer) is None
    assert _verdict(tmp_path) == ("checked", [])


@pytest.mark.parametrize(("prompt", "source", "stated", "answer"), [
    (PROMPT_EN, SOURCE_EN, STATED_EN, UNSUPPORTED_EN),
    (PROMPT_DE, SOURCE_DE, STATED_DE, UNSUPPORTED_DE),
])
def test_statement_in_an_uncited_document_does_not_support_the_negative(tmp_path, prompt, source, stated, answer):
    _start(tmp_path, prompt, (KEY, source), (OTHER, stated))
    assert _stop(tmp_path, answer)
    assert _verdict(tmp_path) == ("revise", [ISSUE])


PENDING_EN = "The workaround is live on two nodes. The rollout to the remaining nodes is pending."
PENDING_DE = "Der Workaround ist auf zwei Knoten live. Die Ausrollung auf die übrigen Knoten steht noch aus."
LEAD_EN = "According to the report, the workaround is live on two nodes and"
LEAD_DE = "Laut Bericht ist der Workaround auf zwei Knoten live,"
CLAIMS = [
    (PROMPT_EN, SOURCE_EN, PENDING_EN, LEAD_EN, claim) for claim in (
        "the issue is not fixed", "the issue is not permanently fixed", "the issue has not been resolved",
        "the issue remains unresolved")
] + [
    (PROMPT_DE, SOURCE_DE, PENDING_DE, LEAD_DE, claim) for claim in (
        "das Problem ist nicht behoben", "das Problem ist noch nicht endgültig behoben",
        "das Problem ist nicht gelöst", "das Problem bleibt ungelöst")
]


@pytest.mark.parametrize("pending", [False, True], ids=["planned", "pending"])
@pytest.mark.parametrize(("prompt", "planned_source", "pending_source", "lead", "claim"), CLAIMS)
def test_outstanding_rollout_does_not_support_an_unfixed_issue(
        tmp_path, pending, prompt, planned_source, pending_source, lead, claim):
    _start(tmp_path, prompt, (KEY, pending_source if pending else planned_source))
    assert _stop(tmp_path, f"{lead} {claim} {KEY}.")
    assert _verdict(tmp_path) == ("revise", [ISSUE])


@pytest.mark.parametrize(("prompt", "planned_source", "pending_source", "lead", "claim"), CLAIMS)
def test_explicitly_reported_unfixed_issue_is_accepted(
        tmp_path, prompt, planned_source, pending_source, lead, claim):
    stated = f"{claim[0].upper()}{claim[1:]}."
    _start(tmp_path, prompt, (KEY, f"{planned_source} {stated}"))
    assert _stop(tmp_path, f"{lead} {claim} {KEY}.") is None
    assert _verdict(tmp_path) == ("checked", [])


@pytest.mark.parametrize(("prompt", "source", "answer"), [
    (PROMPT_EN, f"{PENDING_EN} The underlying issue remains unresolved.", UNSUPPORTED_EN),
    (PROMPT_EN, f"{SOURCE_EN} The underlying issue remains unresolved.", UNSUPPORTED_EN),
    (PROMPT_DE, f"{PENDING_DE} Das eigentliche Problem ist weiterhin nicht gelöst.", UNSUPPORTED_DE),
    (PROMPT_DE, f"{SOURCE_DE} Das eigentliche Problem ist weiterhin nicht gelöst.", UNSUPPORTED_DE),
    # A pending rollout still supports the claim that this rollout has not happened.
    (PROMPT_EN, PENDING_EN,
     f"According to the report, the workaround has not been rolled out to the remaining nodes {KEY}."),
    (PROMPT_DE, PENDING_DE,
     f"Laut Bericht ist der Workaround auf den übrigen Knoten noch nicht ausgerollt {KEY}."),
])
def test_equivalent_statement_or_matching_rollout_claim_is_accepted(tmp_path, prompt, source, answer):
    _start(tmp_path, prompt, (KEY, source))
    assert _stop(tmp_path, answer) is None
    assert _verdict(tmp_path) == ("checked", [])


@pytest.mark.parametrize(("prompt", "source", "answer"), [
    (PROMPT_EN, PENDING_EN, "According to the report, the validity of the measurement remains unresolved"),
    (PROMPT_EN, PENDING_EN, "It is not verified whether the issue is permanently fixed"),
    (PROMPT_EN, PENDING_EN, "The sources do not establish that the issue remains unresolved"),
    (PROMPT_EN, PENDING_EN, "According to the report, the workaround cannot permanently fix the issue"),
    (PROMPT_EN, PENDING_EN, "According to the report, the issue cannot be permanently fixed by the workaround"),
    (PROMPT_DE, PENDING_DE, "Laut Bericht ist die Frage der Gültigkeit noch nicht gelöst"),
    (PROMPT_DE, PENDING_DE, "Es ist nicht belegt, dass das Problem endgültig behoben ist"),
    (PROMPT_DE, PENDING_DE, "Es ist unklar, ob das Problem noch nicht endgültig behoben ist"),
    (PROMPT_DE, PENDING_DE, "Laut Bericht kann das Problem mit dem Workaround nicht endgültig behoben werden"),
])
def test_open_validity_missing_proof_and_impossibility_raise_no_warning(tmp_path, prompt, source, answer):
    _start(tmp_path, prompt, (KEY, source))
    assert _stop(tmp_path, f"{answer} {KEY}.") is None
    assert _verdict(tmp_path) == ("checked", [])


def test_repeated_unsupported_negative_stays_a_warning(tmp_path):
    _start(tmp_path, PROMPT_EN, (KEY, SOURCE_EN))
    assert _stop(tmp_path, UNSUPPORTED_EN)
    assert _stop(tmp_path, UNSUPPORTED_EN) is None
    assert _verdict(tmp_path) == ("warning", [ISSUE])


@pytest.mark.parametrize(("prompt", "source", "unsupported", "cautious"), LANGUAGES)
def test_first_and_correction_round_carry_the_shared_guidance(tmp_path, prompt, source, unsupported, cautious):
    _start(tmp_path, prompt, (KEY, source))
    # An unrelated problem triggers this correction, so the guidance cannot come from the specific rule.
    correction = _stop(tmp_path, cautious.replace(KEY, OTHER))
    assert _verdict(tmp_path) == ("revise", ["unknown_key"])
    assert qa._RULES[ISSUE] not in correction
    for guidance in (qa.guide_job(prompt), correction):
        assert len(DISTINCTION.findall(guidance)) == 1
        assert EXCEPTION.search(guidance)


def test_another_opened_passage_in_same_revision_is_not_a_citation(tmp_path):
    _start(tmp_path, PROMPT_EN, (KEY, PENDING_EN), (KEY.split(":")[0] + ":9", STATED_EN))
    assert _stop(tmp_path, UNSUPPORTED_EN)
    assert _verdict(tmp_path) == ("revise", [ISSUE])


@pytest.mark.parametrize(("prompt", "claim", "pending"), [
    (PROMPT_DE, "Das Problem konnte nicht behoben werden.", PENDING_DE),
    (PROMPT_EN, "None of the bugs were fixed.", PENDING_EN),
    (PROMPT_EN, "The problem could not be fixed.", PENDING_EN),
])
@pytest.mark.parametrize("supported", [True, False])
def test_reported_failed_attempt_needs_direct_support(tmp_path, prompt, claim, pending, supported):
    _start(tmp_path, prompt, (KEY, claim if supported else pending))
    lead = "Laut Bericht" if prompt == PROMPT_DE else "According to the report"
    _stop(tmp_path, f"{lead}: {claim[:-1]} {KEY}.")
    assert _verdict(tmp_path) == (("checked", []) if supported else ("revise", [ISSUE]))


@pytest.mark.parametrize("cited", [7, 9])
def test_only_the_labelled_passage_can_support_a_resolution_claim(tmp_path, cited):
    _start(tmp_path, PROMPT_EN)
    other = KEY.split(":")[0] + ":9"
    qa.observe(tmp_path, {"prompt_id": tmp_path.name, "hook_event_name": "PostToolUse",
                          "tool_name": "mcp__octryx-knowledge__knowledge_read",
                          "tool_response": {"state": "ok", "passage_keys": [KEY, other],
                                            "text": f"[{KEY}]\n{PENDING_EN}\n\n[{other}]\n{STATED_EN}"}})
    _stop(tmp_path, UNSUPPORTED_EN.replace(KEY, KEY if cited == 7 else other))
    assert _verdict(tmp_path) == (("checked", []) if cited == 9 else ("revise", [ISSUE]))
