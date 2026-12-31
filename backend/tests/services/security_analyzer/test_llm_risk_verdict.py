"""A risk model's answer becomes a finding by the thresholds; the model can tighten the action, never relax it."""

import pytest

import tests.support.isolated_environment  # noqa: F401, I001 - before any app import
from app.services.security_analyzer.risk_verdict import risk_finding


def _finding(payload):
    return risk_finding(payload, review_threshold=40, deny_threshold=80)


@pytest.mark.parametrize(("payload", "action", "risk_level", "score"), [
    ({"score": 39}, "allow", "low", 39),
    ({"score": 40}, "review", "medium", 40),
    ({"score": "80.9"}, "deny", "high", 80),
    ({"score": 500}, "deny", "critical", 100),
    ({"score": -3}, "allow", "low", 0),
    ({}, "review", "medium", 40),
    ({"score": "high"}, "review", "medium", 40),
    ({"score": 10, "recommended_action": " DENY "}, "deny", "low", 10),
    ({"score": 90, "recommended_action": "allow"}, "deny", "critical", 90),
    ({"score": 10, "recommended_action": "run"}, "allow", "low", 10),
    ({"score": 10, "risk_level": "High"}, "allow", "high", 10),
])
def test_action_and_risk(payload, action, risk_level, score):
    finding = _finding(payload)
    assert (finding.action, finding.risk_level, finding.details["score"]) == (action, risk_level, score)


def test_reason_and_signals_are_normalized():
    assert _finding({"signals": "text"}).details["signals"] == []
    finding = _finding({"signals": [" a ", "", 1], "reason": " why "})
    assert (finding.details["signals"], finding.reason) == (["a", "1"], "why")
    assert _finding({}).reason == "LLM risk analyzer provided no reason."
