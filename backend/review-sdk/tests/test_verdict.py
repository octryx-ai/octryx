"""The verdict contract: what a reviewer's answer must look like and the record it becomes."""

from __future__ import annotations

import json
from dataclasses import FrozenInstanceError

import pytest
from octryx_review import verdict as contract
from octryx_review.verdict import (
    MAX_ACCEPTANCE,
    MAX_ACCEPTANCE_TEXT,
    MAX_REPLIES,
    MAX_REPLY_CHARS,
    Finding,
    Verdict,
    finding_from,
    parse_acceptance,
    parse_assumptions,
    parse_verdict,
    verdict_from_record,
)


def _raw(**changes):
    return {"severity": "high", "file": "src/a.py", "line": 7, "fix": "Close the file", **changes}


def _changes(*findings, **extra):
    return {"verdict": "changes", "summary": "One gap.", "findings": list(findings), **extra}


def test_every_public_name_exists():
    assert len(set(contract.__all__)) == len(contract.__all__)
    assert all(hasattr(contract, name) and not name.startswith("_") for name in contract.__all__)


def test_a_finding_is_normalised_and_rendered():
    finding = finding_from(_raw(severity=" HIGH ", file=" src/a.py ", fix=" Close the file "))
    assert finding == Finding("high", "src/a.py", 7, "Close the file")
    assert finding.render() == "src/a.py:7 [high] Close the file"


@pytest.mark.parametrize("raw", [None, "text", [], _raw(severity="critical"), _raw(severity=None), _raw(fix="  ")])
def test_an_unusable_finding_is_refused(raw):
    assert finding_from(raw) is None


@pytest.mark.parametrize("line", [None, 0, -3, "7", 7.0, True])
def test_a_finding_without_a_usable_line_points_at_line_one(line):
    assert finding_from(_raw(line=line)).line == 1


def test_a_finding_without_a_file_concerns_the_work_item():
    assert finding_from(_raw(file=None)).file == "(work item)"


def test_long_file_names_and_ids_are_cut_but_the_fix_is_not():
    finding = finding_from(_raw(file="f" * 400, id="F" * 40, fix="x" * 5000))
    assert (len(finding.file), len(finding.id), len(finding.fix)) == (300, 20, 5000)


@pytest.mark.parametrize(("start", "expected"), [(5, 5), (7, 7), (8, 7), (0, 7), (None, 7), ("5", 7), (True, 7)])
def test_a_suggestion_starts_in_front_of_its_line_or_on_it(start, expected):
    finding = finding_from(_raw(suggestion="    close()\n", start_line=start))
    assert (finding.suggestion, finding.start_line) == ("    close()\n", expected)


@pytest.mark.parametrize("suggestion", [None, "", "  \n", ["x"]])
def test_a_start_line_without_a_suggestion_is_dropped(suggestion):
    finding = finding_from(_raw(suggestion=suggestion, start_line=5))
    assert (finding.suggestion, finding.start_line) == ("", 0)


def test_only_the_newest_replies_are_kept_and_each_is_cut():
    replies = ["first", " ", 4, "second", " third ", "y" * (MAX_REPLY_CHARS + 1)]
    kept = finding_from(_raw(replies=replies)).replies
    assert kept == ("second", "third", "y" * MAX_REPLY_CHARS)
    assert len(kept) == MAX_REPLIES
    assert finding_from(_raw(replies="not a list")).replies == ()


def test_the_finding_record_leaves_out_empty_optional_fields():
    assert Finding("low", "a.py", 1, "Rename").to_dict() == {
        "severity": "low", "file": "a.py", "line": 1, "fix": "Rename"}
    full = Finding("low", "a.py", 3, "Rename", "F1", "new\n", 2, ("why?",))
    assert list(full.to_dict().items()) == [
        ("severity", "low"), ("file", "a.py"), ("line", 3), ("fix", "Rename"), ("id", "F1"),
        ("suggestion", "new\n"), ("start_line", 2), ("replies", ["why?"])]


def test_findings_and_verdicts_are_immutable():
    with pytest.raises(FrozenInstanceError):
        Finding("low", "a.py", 1, "Rename").line = 2
    with pytest.raises(FrozenInstanceError):
        Verdict("pass", "", ()).verdict = "changes"


def test_a_pass_may_carry_low_findings_only():
    answer = {"verdict": " PASS ", "summary": " Fine. ", "findings": [_raw(severity="low")]}
    verdict = parse_verdict(answer)
    assert verdict.passed and verdict.summary == "Fine." and len(verdict.findings) == 1
    for severity in sorted(contract.BLOCKING_SEVERITIES):
        assert parse_verdict({**answer, "findings": [_raw(severity=severity)]}) is None


def test_changes_need_a_finding():
    assert parse_verdict(_changes()) is None
    verdict = parse_verdict(_changes(_raw(severity="low")))
    assert verdict.verdict == contract.VERDICT_CHANGES and not verdict.passed


def test_a_pass_without_a_findings_key_has_none():
    assert parse_verdict({"verdict": "pass"}) == Verdict("pass", "", ())


@pytest.mark.parametrize("answer", [
    None, "pass", [], {}, {"verdict": "approve"}, {"verdict": "pass", "findings": {}},
    _changes(_raw(), _raw(severity="unknown")), _changes(_raw(), "text"),
])
def test_an_answer_outside_the_contract_is_refused_as_a_whole(answer):
    assert parse_verdict(answer) is None


def test_the_minimal_record_has_no_optional_lists():
    assert parse_verdict({"verdict": "pass", "summary": "Fine."}).to_dict() == {
        "verdict": "pass", "summary": "Fine.", "findings": []}


def test_a_full_record_survives_json_and_reads_back_equal():
    answer = _changes(
        _raw(id="F1", suggestion="close()\n", start_line=6, replies=["Is this needed?"]),
        assumptions=["Is 5 intended?"],
        walkthrough=[{"file": "src/a.py", "change": "Reads the file"}],
        acceptance=[{"criterion": "AC1", "status": "covered", "evidence": "src/a.py:7"}],
    )
    verdict = parse_verdict(answer)
    record = verdict.to_dict()
    assert record == answer
    assert list(record) == ["verdict", "summary", "findings", "assumptions", "walkthrough", "acceptance"]
    assert verdict_from_record(json.loads(json.dumps(record))) == verdict


@pytest.mark.parametrize("record", [None, "pass", [{"verdict": "pass"}], {"verdict": "running"}])
def test_a_record_without_a_verdict_reads_as_none(record):
    assert verdict_from_record(record) is None


def test_the_walkthrough_keeps_complete_entries_only():
    entries = [{"file": " a.py ", "change": " Adds x "}, {"file": "b.py"}, {"change": "y"}, "text"]
    assert parse_verdict({"verdict": "pass", "walkthrough": entries}).walkthrough == (("a.py", "Adds x"),)
    assert parse_verdict({"verdict": "pass", "walkthrough": "text"}).walkthrough == ()


def test_assumptions_are_plain_non_empty_texts():
    assert parse_assumptions([" Is 5 intended? ", "", 7, None, {"a": 1}]) == ("Is 5 intended?", "7")
    assert parse_assumptions("Is 5 intended?") == ()


def test_acceptance_rows_need_a_criterion_and_a_known_status():
    rows = [{"criterion": " AC1 ", "status": " Covered ", "evidence": " a.py:1 "}, {"criterion": "AC2", "status": "ok"},
            {"status": "missing"}, "text", {"criterion": "AC3", "status": "missing"}]
    assert parse_acceptance(rows) == (("AC1", "covered", "a.py:1"), ("AC3", "missing", ""))
    assert parse_acceptance({"criterion": "AC1"}) == ()


def test_acceptance_is_bounded_in_rows_and_text():
    over = MAX_ACCEPTANCE_TEXT + 1
    row = {"criterion": "c" * over, "status": "partial", "evidence": "e" * over}
    parsed = parse_acceptance([row] * (MAX_ACCEPTANCE + 1))
    assert len(parsed) == MAX_ACCEPTANCE
    assert parsed[0] == ("c" * MAX_ACCEPTANCE_TEXT, "partial", "e" * MAX_ACCEPTANCE_TEXT)
