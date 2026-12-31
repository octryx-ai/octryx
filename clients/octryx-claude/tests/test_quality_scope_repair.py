"""Scope repairs keep their evidence and the original review budget."""

from octryx_claude.answer_quality_review import _extra_retries, _reminders


def test_scope_guidance_retains_subject_and_source_without_echoing_draft():
    guidance = " ".join(_reminders("private draft", ["unbounded_absence", "missing_part"],
                                   [], set(), {"keys": True}))
    assert "same subject" in guidance
    assert "reviewed passage" in guidance
    assert "when translating" in guidance
    assert "supporting key" in guidance
    assert "private draft" not in guidance


def test_scope_repair_does_not_start_another_content_loop(tmp_path):
    (tmp_path / "quality-job").touch()
    prior = {"retried": True, "first_issues": ["short_key", "unbounded_absence"]}
    assert _extra_retries(tmp_path, "changed", ["uncited_claim", "unbounded_absence"], prior) == (False, False)
