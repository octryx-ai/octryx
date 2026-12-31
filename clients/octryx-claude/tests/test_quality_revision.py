"""A correction keeps the user's word limit and exact evidence, and the number of corrections stays bounded."""

import pytest

from octryx_claude import answer_quality as qa

KEY = "a" * 32 + ":7"
UNKNOWN = "b" * 32 + ":2"
BRIEF = "Answer briefly with evidence keys and knowledge_read."
CLAIM = f"According to the report, the plan was not implemented {KEY}."
CORRECTED = f"According to the report, the export is not possible {KEY}. Implementation is not verified."
LONG = CORRECTED + " word" * 130


def _job(folder, prompt=BRIEF):
    (folder / "quality-job").touch()
    qa.instructions(folder, prompt, qa._digest(folder.name)[:24])
    qa.observe(folder, {"prompt_id": folder.name, "hook_event_name": "PostToolUse",
                        "tool_name": "mcp__octryx_knowledge__knowledge_read",
                        "tool_response": {"state": "ok", "passage_keys": [KEY], "text": "The export is not possible."}})


def _check(folder, answer, kept=None):
    result = {"result_text": answer}
    return qa.check_job(folder, result, kept), result


def _verdict(folder):
    return qa.read_json(next(folder.glob("quality-verdict-*")))


def test_overlong_correction_of_an_unsupported_claim_gets_one_length_revision(tmp_path):
    _job(tmp_path)
    first, _ = _check(tmp_path, CLAIM)
    assert _verdict(tmp_path)["issues"] == ["nonimplementation_claim"]
    second, _ = _check(tmp_path, LONG)
    assert _verdict(tmp_path)["issues"] == ["too_long"] and _verdict(tmp_path)["state"] == "revise"
    for feedback in (first, second):
        assert "at most 130 words" in feedback and "Aim for 91–104 words" in feedback
        assert "exact key" in feedback
    assert "over the limit by" in second and "over the limit by" not in first
    assert "word word" not in second and "export" not in second
    final, result = _check(tmp_path, CORRECTED)
    assert final is None and result == {"result_text": CORRECTED}
    assert _verdict(tmp_path)["state"] == "checked"


def test_answer_that_stays_too_long_is_a_warning_and_is_not_truncated(tmp_path):
    _job(tmp_path)
    assert _check(tmp_path, CLAIM)[0] and _check(tmp_path, LONG)[0]
    still_long = LONG + " more"
    assert _check(tmp_path, still_long) == (None, {"result_text": still_long})
    assert _verdict(tmp_path)["state"] == "warning" and _verdict(tmp_path)["issues"] == ["too_long"]


def test_length_revision_keeps_the_evidence_check_and_a_fixed_number_of_corrections(tmp_path):
    _job(tmp_path)
    kept = {}
    assert _check(tmp_path, CLAIM, kept)[0] and _check(tmp_path, LONG, kept)[0]
    invented = CORRECTED.replace(KEY, UNKNOWN)
    feedback, _ = _check(tmp_path, invented, kept)
    assert qa._RULES["unknown_key"] in feedback and "Aim for 91–104 words" in feedback
    assert _check(tmp_path, invented, kept) == (None, {"result_text": LONG})
    assert _verdict(tmp_path)["state"] == "warning" and _verdict(tmp_path)["issues"] == ["too_long"]
    final, result = _check(tmp_path, invented, kept)
    assert final == "" and result["error"] == "answer_quality_unresolved"
    assert _check(tmp_path, LONG, kept)[0] is None


@pytest.mark.parametrize("marks", ["_", "__", "___", "*", "**", "`"])
def test_an_emphasised_key_is_outside_the_word_limit(marks):
    record = qa.facts({"passage_keys": [KEY]}, reading=True, salt="")
    text = "word " * 130 + f"{marks}{KEY}{marks}."
    assert qa.findings(text, [record], {"limit": 130}, "") == []
    assert qa.findings("word " + text, [record], {"limit": 130}, "") == ["too_long"]


def test_a_length_problem_already_reported_is_not_retried(tmp_path):
    _job(tmp_path)
    assert _check(tmp_path, CLAIM + " word" * 130)[0]
    assert set(_verdict(tmp_path)["issues"]) == {"too_long", "nonimplementation_claim"}
    assert _check(tmp_path, LONG)[0] is None
    assert _verdict(tmp_path)["state"] == "warning"


@pytest.mark.parametrize(("limit", "target"), [
    (130, "Aim for 91–104 words."), (45, "Aim for 31–36 words."), (20, "Aim for 14–16 words."),
    (2, "Aim for 1 words."),
])
def test_every_revision_ends_with_the_exact_limit_and_a_lower_target(tmp_path, limit, target):
    _job(tmp_path, f"Use at most {limit} words with evidence keys and knowledge_read.")
    feedback, _ = _check(tmp_path, f"Reference {UNKNOWN}")
    ending = feedback[feedback.index("The complete corrected answer"):]
    assert f"within {limit} words" in ending and target in ending
    # The feedback becomes the next prompt, so it must not read as a different limit.
    assert qa.word_limit(feedback) == limit


def test_revision_without_a_requested_limit_adds_none(tmp_path):
    _job(tmp_path, "Use evidence keys and knowledge_read.")
    feedback, _ = _check(tmp_path, CLAIM)
    assert "Aim for" not in feedback and "words of prose" not in feedback
    assert qa.word_limit(feedback) == 0
    assert _check(tmp_path, LONG)[0] is None and _verdict(tmp_path)["state"] == "checked"


def test_native_hook_does_not_replace_a_grounded_correction_for_length(tmp_path):
    _job(tmp_path)
    (tmp_path / "quality-job").unlink()
    hook = {"prompt_id": tmp_path.name, "hook_event_name": "Stop", "last_assistant_message": CLAIM}
    assert qa.review(tmp_path, hook)["decision"] == "block"
    assert qa.review(tmp_path, {**hook, "last_assistant_message": LONG}) is None
    assert _verdict(tmp_path)["state"] == "warning"
