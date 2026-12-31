"""Webhook parity and external step ownership across interrupted worker turns."""

from dataclasses import replace
from datetime import datetime
from types import SimpleNamespace

import pytest

from app.services.workflow_runs import external_step as steps
from app.services.workflow_runs.watch_events import ci_event


@pytest.mark.parametrize("conclusion", [None, "", "neutral", "skipped", "unexpected"])
def test_an_unjudgeable_workflow_is_not_a_failed_build(conclusion):
    payload = {"action": "completed", "workflow_run": {"conclusion": conclusion}}
    assert ci_event(payload, {"X-GitHub-Event": "workflow_run"}) is None


@pytest.mark.parametrize("result", [None, "", "NOT_BUILT", "unexpected"])
def test_an_unjudgeable_build_is_not_a_failure(result):
    assert ci_event({"name": "build", "build": {"phase": "COMPLETED", "status": result}}, {}) is None


def test_a_lease_is_not_expired_just_because_its_clock_uses_another_offset():
    assert steps._live({"since": "2026-01-01T10:00:00-02:00"}, datetime(2026, 1, 1, 12, 1))


def test_checkpoint_belongs_to_one_run_and_the_original_facts():
    facts = {"revision": {"id": 3}, "optional": None}
    held = steps.HeldStep("r", "step", "owner", 1, "node", 1, facts)
    run = SimpleNamespace(id="r", state_version=1, current_node_id="node", node_state={"entry": 1},
                          status="running", context={steps.IN_FLIGHT_KEY: {"step": {"token": "owner"}}})
    assert steps._moved(run, replace(held, run_id="other"), facts) == ["run_id"]
    facts["revision"]["id"] = 4
    del facts["optional"]
    assert steps._moved(run, held, facts) == ["fact:revision", "fact:optional"]


@pytest.mark.parametrize("raw,expected", [
    ("SUCCESS", "ci.succeeded"), ("FAILURE", "ci.failed"), ("UNSTABLE", "ci.failed"), ("ABORTED", "ci.failed"),
])
def test_confirmed_build_events_still_resolve(raw, expected):
    event = ci_event({"name": "build", "build": {"phase": "FINALIZED", "status": raw, "number": 8}}, {})
    assert event.condition == expected and event.build_number == "8"


@pytest.mark.parametrize("raw,expected", [
    ("success", "ci.succeeded"), ("failure", "ci.failed"), ("cancelled", "ci.failed"), ("timed_out", "ci.failed"),
])
def test_confirmed_action_events_still_resolve(raw, expected):
    event = ci_event({"action": "completed", "workflow_run": {"conclusion": raw}}, {"X-GitHub-Event": "workflow_run"})
    assert event.condition == expected
