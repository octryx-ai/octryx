"""A single documented interval carries a unit even without an earlier value."""

import pytest

from octryx_claude import answer_quality as qa


@pytest.mark.parametrize(("claim", "wrong"), [
    ("Die Datei wird alle 2 Sekunden geladen.", True),
    ("The file is loaded every 2 seconds.", True),
    ("The file is loaded every 120 seconds.", False),
    ("The file is loaded every 2 minutes.", False),
    ("The folder is loaded every 2 seconds.", False),
    ("The file is checked every 2 seconds.", False),
    ("Does the file load every 2 seconds?", False),
    ("The file was previously loaded every 2 seconds.", False),
])
def test_only_matching_operation_and_subject(claim, wrong):
    key = "a" * 32 + ":9"
    record = qa.facts({"state": "ok", "text": "The file is loaded every 2 minutes.",
                       "passage_keys": [key]}, reading=True, salt="s")
    assert ("interval_scope" in qa.findings(f"{claim} {key}", [record], {}, "s")) == wrong
