"""A whitespace check stays in the plan but is no functional validation, and a repository without tests is named."""

from __future__ import annotations

import pytest

from app.models import WorkItem, WorkItemChangeUnit
from app.services.secure_work.plans.acceptance_coverage import (
    acceptance_coverage_blockers,
    evaluate_acceptance_coverage,
    is_whitespace_check_only,
    normalize_acceptance_criteria,
)
from app.services.secure_work.plans.deterministic_plan_data import _plan_data_from_inputs

WHITESPACE = "git diff --check"
TESTS = "make test"


def _unit(name: str, commands: list[str], test_commands: list[str]) -> WorkItemChangeUnit:
    return WorkItemChangeUnit(
        id=f"unit-{name}", work_item_id="item", repository_name=name, branch_name="feature/change",
        scope=f"Change {name}", validation_commands_json=commands,
        reviewer_policy_json={"command_profile": {"test_commands": test_commands}},
        missing_profile_fields_json=[], status="planned",
    )


def _plan(*units: WorkItemChangeUnit, **payload) -> dict:
    item = WorkItem(source_type="tracker", source_instance="test", source_key="ITEM-1", title="Change")
    return _plan_data_from_inputs(item=item, units=list(units), reviewer_payload={}, workflow=None, payload=payload)


def _blockers(plan: dict, verified: list[str] | None = None) -> list[str]:
    return acceptance_coverage_blockers(
        plan_type="", criteria=plan["acceptance_criteria"], validation_plan=plan["validation_plan"],
        has_change_units=bool(plan["change_units"]), human_verified_ids=verified or [],
    )


@pytest.mark.parametrize("command", [
    WHITESPACE,
    "git diff --cached --check",
    "git -C service --no-pager diff --check main...HEAD -- src",
    "cd service && git diff --check || exit 1",
    "git diff --check\ngit diff --cached --check",
    "bash -c 'git diff --check'",
])
def test_whitespace_checks_are_recognized(command):
    assert is_whitespace_check_only(command)


@pytest.mark.parametrize("command", [
    TESTS,
    "git diff --check && make test",
    "git diff --check\nmake test",
    "bash -c 'git diff --check && make test'",
    "git diff --exit-code",
    "git diff -- --check",
    "echo 'git diff --check'",
    "make lint",
    "git diff --check 'unterminated",
    "",
])
def test_other_commands_are_not_discounted(command):
    assert not is_whitespace_check_only(command)


def test_two_repositories_with_only_whitespace_checks_are_both_blocked():
    plan = _plan(_unit("service", [WHITESPACE], []), _unit("client", [WHITESPACE], []))

    assert [entry["command"] for entry in plan["validation_plan"]] == [WHITESPACE]
    blockers = _blockers(plan)
    assert len(blockers) == 2
    assert all("whitespace check" in blocker for blocker in blockers)
    assert _blockers(plan, ["AC1", "AC2"]) == []


def test_tests_of_one_repository_do_not_cover_the_other():
    plan = _plan(_unit("service", [WHITESPACE, TESTS], [TESTS]), _unit("client", [WHITESPACE], []))

    assert [entry["command"] for entry in plan["validation_plan"]] == [WHITESPACE, TESTS]
    blockers = _blockers(plan)
    assert len(blockers) == 1 and blockers[0].startswith("AC2:")
    assert len(plan["open_questions"]) == 1 and "client" in plan["open_questions"][0]


def test_unconfigured_tests_are_distinguished_from_tests_left_out_of_the_unit():
    plan = _plan(
        _unit("omitted", [WHITESPACE], [TESTS]),
        _unit("unconfigured", [WHITESPACE], [WHITESPACE]),
        _unit("empty", [], []),
    )

    omitted, unconfigured, empty = plan["open_questions"]
    assert "omitted" in omitted and TESTS in omitted
    assert unconfigured.startswith("No functional test command is configured for unconfigured.")
    assert empty.startswith("No functional test command is configured for empty.")
    profiles = plan["evidence"]["repository_command_profiles"]
    assert [(entry["functional_validation"], entry["test_commands_configured"]) for entry in profiles] == [
        ("whitespace_check_only", True), ("whitespace_check_only", False), ("missing", False),
    ]


def test_functional_unit_and_requested_validation_ask_nothing():
    assert _plan(_unit("service", ["make build"], []))["open_questions"] == []

    criteria = [{"id": "AC1", "text": "Works", "validation_commands": [TESTS]}]
    plan = _plan(_unit("service", [WHITESPACE], []), validation_plan=[TESTS], acceptance_criteria=criteria)
    assert plan["open_questions"] == []
    assert _blockers(plan) == []


def test_whitespace_check_is_reported_and_still_covers_a_plan_that_changes_no_code():
    criteria = normalize_acceptance_criteria([{"text": "Clean text", "validation_commands": [WHITESPACE]}])
    validation_plan = [{"command": WHITESPACE, "source": "manual"}]

    report = evaluate_acceptance_coverage(criteria, validation_plan)
    assert report["uncovered_ids"] == ["AC1"]
    assert report["enforceable_commands"] == [WHITESPACE]
    assert report["criteria"][0]["matched_commands"] == [WHITESPACE]
    assert report["criteria"][0]["whitespace_check_only"] is True

    shared = {"criteria": criteria, "validation_plan": validation_plan, "human_verified_ids": []}
    assert acceptance_coverage_blockers(plan_type="documentation", has_change_units=False, **shared) == []
    assert len(acceptance_coverage_blockers(plan_type="coding_change", has_change_units=False, **shared)) == 1


def test_one_requested_command_cannot_cover_another_repository_or_hide_missing_checks():
    plan = _plan(_unit("service", [TESTS], [TESTS]), _unit("client", [WHITESPACE], []),
                 validation_plan=[TESTS], open_questions=["Who verifies the release?"])
    assert "Who verifies the release?" in plan["open_questions"]
    assert any("client" in question for question in plan["open_questions"])


def test_unknown_plan_and_plan_with_live_units_require_validation():
    from fastapi import HTTPException

    from app.models import WorkChangePlan
    from app.services.secure_work.plans.decision_gate import _validated_decision

    for kind, active in (("unknown", False), ("analysis", True)):
        plan = WorkChangePlan(status="ready_for_review", evidence_json={"plan_type": kind})
        with pytest.raises(HTTPException) as error:
            _validated_decision(plan, {"action": "approve"}, active_units=active)
        assert error.value.detail["error"] == "acceptance_coverage_incomplete"
