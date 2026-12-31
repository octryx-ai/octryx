import json

import pytest

from octryx_claude import answer_quality as qa

KEY = "a" * 32 + ":7"
OTHER = "b" * 32 + ":9"


@pytest.mark.parametrize(("source", "claim", "flag"), [
    ("Measured extra space: about +42 MB per unit.", "Pro Einheit werden etwa 42 MB geschätzt.", True),
    ("Geschätzter Bedarf: 42 MB.", "The measured size was 42 MB.", True),
    ("Measured: 42 MB.", "Gemessen wurden rund 42 MB.", False),
    ("Measured: 42 MB.", "Estimated: 42 GB.", False),
    ("Measured: 42 MB. Estimated: 42 MB.", "Estimated: 42 MB.", False),
    ("Measured: 42 MB. Estimated: 93 MB.", "Estimated: 93 MB.", False),
    ("Not measured: 42 MB.", "Estimated: 42 MB.", False),
    ("Measured: 42 MB.", "Measured, not estimated: 42 MB.", False),
])
def test_measurement_basis(source, claim, flag):
    record = qa.facts({"state": "ok", "passage_keys": [KEY], "text": source}, reading=True, salt="s")
    assert "42 MB" not in json.dumps(record)
    answer = f"{claim.rstrip('.')} [{KEY}]."
    assert ("quantity_basis" in qa.findings(answer, [record], {}, "s")) == flag
    assert "quantity_basis" not in qa.findings(answer.replace(KEY, OTHER), [record], {}, "s")
