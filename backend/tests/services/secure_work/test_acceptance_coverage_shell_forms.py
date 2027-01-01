"""Shell forms of a whitespace check, malformed commands and duplicate criterion ids never widen plan approval."""

from __future__ import annotations

import pytest

from app.services.secure_work.plans.acceptance_coverage import (
    acceptance_coverage_blockers,
    evaluate_acceptance_coverage,
    functional_commands,
    is_whitespace_check_only,
    normalize_acceptance_criteria,
)


def _blockers(criteria: list[dict], commands: list[str], *, plan_type: str = "coding_change",
              verified: list[str] | None = None) -> list[str]:
    return acceptance_coverage_blockers(
        plan_type=plan_type, criteria=criteria, has_change_units=False, human_verified_ids=verified or [],
        validation_plan=[{"command": command, "source": "manual"} for command in commands],
    )


@pytest.mark.parametrize("command", [
    "bash -lc 'git diff --check'",
    "/bin/bash -euo pipefail -c 'git diff --check'",
    "bash -ceu 'git diff --check'",
    "bash --noprofile -lc 'git diff --check'",
    "sh -c \"bash -lc 'git diff --check'\"",
    "eval 'git diff --check'",
    "git diff --check || { echo bad; exit 1; }",
    "{ env LANG=C git diff --check; }",
    "(git diff --check) || exit 1",
    "! git diff --check",
    "if ! git diff --check; then echo bad; exit 1; fi",
    "git diff --check; [ $? -eq 0 ]",
    'test -z "$(git diff --check)"',
    'output="$(git diff --check)"; echo "$output"',
    "git diff --check | cat",
    "git diff --check 2>&1 | tee check.log | tail -n 5",
    "git diff --check | grep -q . && exit 1",
])
def test_shell_forms_of_a_whitespace_check_are_not_functional(command):
    assert is_whitespace_check_only(command)
    assert functional_commands([command]) == []


@pytest.mark.parametrize("command", [
    "true",
    "echo ok",
    "/bin/echo ok",
    "{ echo ok; exit 0; }",
    "bash -lc 'echo ok'",
    "bash -c ''",
    "# make test",
    "",
    "  ",
])
def test_commands_that_run_no_check_are_not_functional(command):
    assert not is_whitespace_check_only(command)
    assert functional_commands([command]) == []


@pytest.mark.parametrize("command", [
    "make test 'unterminated",
    "bash -lc 'make test \"unterminated'",
    "make test &&",
    "make test |",
    "|| make test",
    "bash -c 'make test ||'",
])
def test_malformed_commands_are_not_functional(command):
    assert not is_whitespace_check_only(command)
    assert functional_commands([command]) == []


@pytest.mark.parametrize("command", [
    "make test",
    "bash -lc 'make test'",
    "bash -lc 'git diff --check && make test'",
    "bash scripts/check.sh",
    "bash -e scripts/check.sh",
    "git diff --check || { echo bad; exit 1; }; make test",
    "{ git diff --check; make test; }",
    "if ! make test; then exit 1; fi",
    "make test 2>&1 | tee test.log",
    "git diff --check && grep -q enabled settings.ini",
    "git diff --check && grep -rq enabled",
    "git diff --check && test -f build/output",
    'result="$(make test)" && echo "$result"',
    'test "$(cat VERSION)" = 1.0',
    "cat VERSION",
    "grep -q '|' table.txt",
    "grep -rn 'removed {' src && exit 1 || exit 0",
    "CI=1 make test",
])
def test_legitimate_commands_stay_functional(command):
    assert not is_whitespace_check_only(command)
    assert functional_commands([command]) == [command]


def test_malformed_command_blocks_a_code_plan_only():
    command = "make test 'unterminated"
    criteria = normalize_acceptance_criteria([{"text": "Works", "validation_commands": [command]}])

    blockers = _blockers(criteria, [command])
    assert len(blockers) == 1 and "malformed" in blockers[0] and "whitespace" not in blockers[0]
    assert _blockers(criteria, [command], verified=["AC1"]) == []
    assert _blockers(criteria, [command], plan_type="documentation") == []


def test_report_names_a_whitespace_check_only_when_every_match_is_one():
    commands = ["git diff --check | cat", "true"]
    criteria = normalize_acceptance_criteria([
        {"text": "First", "validation_commands": commands[:1]},
        {"text": "Second", "validation_commands": commands},
    ])
    report = evaluate_acceptance_coverage(criteria, [{"command": command} for command in commands])

    assert report["uncovered_ids"] == ["AC1", "AC2"]
    assert [entry["whitespace_check_only"] for entry in report["criteria"]] == [True, False]


@pytest.mark.parametrize(("raw_ids", "expected"), [
    (["AC2", None], ["AC2", "AC3"]),
    ([None, "AC1"], ["AC2", "AC1"]),
    (["AC2", " AC2 ", "AC3"], ["AC2", "AC4", "AC3"]),
    (["AC2", None, None], ["AC2", "AC3", "AC4"]),
    (["  ", "CUSTOM"], ["AC1", "CUSTOM"]),
])
def test_criterion_ids_are_unique_and_the_first_explicit_id_is_kept(raw_ids, expected):
    criteria = normalize_acceptance_criteria([{"id": value, "text": "Works"} for value in raw_ids])

    assert [entry["id"] for entry in criteria] == expected
    assert normalize_acceptance_criteria(criteria) == criteria


def test_takeover_clears_only_the_named_criterion():
    criteria = normalize_acceptance_criteria([{"id": "AC2", "text": "X"}, {"text": "Y"}])

    blockers = _blockers(criteria, [], verified=["AC2"])
    assert len(blockers) == 1 and blockers[0].startswith('AC3: "Y"')


def test_takeover_of_a_stored_duplicate_id_clears_nothing():
    criteria = [{"id": "AC2", "text": text, "validation_commands": []} for text in ("X", "Y")]

    blockers = _blockers(criteria, [], verified=["AC2"])
    assert len(blockers) == 3
    assert "several criteria share" in blockers[0]
