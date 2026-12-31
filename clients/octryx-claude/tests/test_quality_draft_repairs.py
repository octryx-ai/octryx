"""Correction prompts identify the relevant text without including source or answer content."""

import pytest

from octryx_claude.answer_quality_request import research_brief
from octryx_claude.answer_quality_review import _draft_hints


@pytest.mark.parametrize(("issue", "claim", "guidance"), [
    ("nonimplementation_claim", "**Nicht behoben:** Das ist eine Umgehung.", "workaround"),
    ("nonimplementation_claim", "The change was not implemented.", "workaround"),
    ("cause_attribution", "The update caused the outage.", "symptoms"),
    ("cause_attribution", "Die Änderung löste den Ausfall aus.", "symptoms"),
])
def test_status_and_cause_guidance_locate_claim_without_copying_it(issue, claim, guidance):
    answer = f"Overview.\n\n{claim} Never include private details."
    hints = " ".join(_draft_hints(answer, [issue], {}))
    assert "line 3" in hints and guidance in hints
    assert claim not in hints and "private details" not in hints
    assert not _draft_hints(answer, [], {})


def test_opening_claim_requires_its_own_citation_even_if_details_follow():
    answer = "The setting is 128 MiB.\n\nThe report specifies this value (" + "a" * 32 + ":1)."
    hints = " ".join(_draft_hints(answer, ["uncited_claim"], {"keys": True}))
    assert "opening" in hints and "block 1" in hints
    assert "opening" in research_brief("Use knowledge_read. Why did this change?")
    assert research_brief("Why did this change?") == ""
