"""Correction hints identify the exact task without echoing untrusted draft or evidence text."""

import pytest

from octryx_claude import answer_quality as qa

KEY = "a" * 32 + ":8"
UNKNOWN = "b" * 32 + ":2"


def _session(folder, prompt="Answer briefly with evidence keys and knowledge_read."):
    hook = {"prompt_id": folder.name}
    qa.instructions(folder, prompt, qa._turn(hook))
    qa.observe(folder, {**hook, "hook_event_name": "PostToolUse", "tool_name": "mcp__octryx-knowledge__knowledge_read",
                        "tool_response": {"state": "ok", "passage_keys": [KEY]}})


def _check(folder, answer):
    return qa.check_job(folder, {"result_text": answer})


def test_negative_status_feedback_locates_the_sentence_without_repeating_it(tmp_path):
    _session(tmp_path)
    answer = (f"Laut Bericht ist die Änderung geplant {KEY}.\n\n"
              f"Es gibt einen Plan. Der Entwurf ist geplant, nicht umgesetzt {KEY}.")
    feedback = _check(tmp_path, answer)
    assert "line 3, sentence 2" in feedback and "negative" in feedback and "plan" in feedback
    assert "Entwurf" not in feedback
    assert _check(tmp_path, f"Laut Bericht ist die Änderung geplant {KEY}.") is None


def test_new_conclusion_needs_its_own_nearby_citation(tmp_path):
    _session(tmp_path)
    answer = f"The first size is 12 MiB {KEY}. This was the proposal. The next limit is 96 MiB."
    feedback = _check(tmp_path, answer)
    assert "block 1" in feedback and "sentence 3" in feedback
    assert "96" not in feedback
    assert _check(tmp_path, answer + f" {KEY}") is None


def test_feedback_counts_visible_prose_and_keeps_explicit_limit(tmp_path):
    _session(tmp_path, "Use at most 5 words with evidence keys")
    feedback = _check(tmp_path, f"One two three four five six [{KEY}](https://example.org/a/b)")
    assert "6 words" in feedback and "at most 5 words" in feedback
    assert "example.org" not in feedback and "six" not in feedback


@pytest.mark.parametrize("managed", [False, True])
def test_one_new_writing_problem_after_an_evidence_correction(tmp_path, managed):
    _session(tmp_path)
    if managed:
        (tmp_path / "quality-job").touch()
    assert _check(tmp_path, f"An unverified reference {UNKNOWN}")
    revision = f"The change was deployed {KEY}."
    feedback = _check(tmp_path, revision)
    assert "line 1" in feedback
    assert _check(tmp_path, revision) is None
    verdict = qa.read_json(next(tmp_path.glob("quality-verdict-*")))
    assert verdict["state"] == "warning" and verdict["issues"] == ["unattributed_status"]
    assert _check(tmp_path, f"A further unverified reference {UNKNOWN}") == ""


def test_an_active_stop_hook_never_requests_another_turn(tmp_path):
    _session(tmp_path)
    assert _check(tmp_path, f"Unverified {UNKNOWN}")
    assert qa.review(tmp_path, {"prompt_id": tmp_path.name, "hook_event_name": "Stop", "stop_hook_active": True,
                                "last_assistant_message": f"It is deployed {KEY}."}) is None
