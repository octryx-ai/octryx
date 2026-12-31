"""Contract tests for the review engine: explicit checks and fail-closed aggregation."""

from dataclasses import FrozenInstanceError, dataclass, replace

import pytest
from octryx_review.engine import CheckResult, Issue, ReviewReport, ReviewRequest, review

MODIFIED = """\
diff --git a/src/app.py b/src/app.py
index 1111111..2222222 100644
--- a/src/app.py
+++ b/src/app.py
@@ -1,3 +1,4 @@
 import os
-old = 1
+new = 1
+++ counter
 tail
@@ -10,2 +11,3 @@ def run():
 keep
+added()
 end
"""
DELETED = """\
diff --git a/gone.py b/gone.py
deleted file mode 100644
index 4444444..0000000
--- a/gone.py
+++ /dev/null
@@ -1 +0,0 @@
--- dashes
"""
REQUEST = ReviewRequest(base_revision="base", target_revision="target", diff=MODIFIED)
ISSUE = Issue("R1", "high", "src/app.py", 2, "Wrong value", "Use the old value")


@dataclass(frozen=True)
class StaticCheck:
    key: str = "static"
    result: object = CheckResult()

    def check(self, request: ReviewRequest) -> CheckResult:
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


def found(*issues: object) -> StaticCheck:
    return StaticCheck(result=CheckResult(issues=issues))


def test_clean_complete_review_passes() -> None:
    report = review(REQUEST, [StaticCheck()], required=("static",), current_revision="target")
    assert (report.status, report.issues, report.reasons) == ("pass", (), ())
    assert (report.target_revision, report.checked_keys) == ("target", ("static",))


def test_report_names_the_base_it_was_reviewed_against() -> None:
    report = review(REQUEST, [StaticCheck()])
    other = review(replace(REQUEST, base_revision="older"), [StaticCheck()])
    assert (report.status, report.base_revision) == ("pass", "base")
    assert (other.status, other.base_revision) == ("pass", "older")
    assert report != other
    assert review(replace(REQUEST, diff=""), [StaticCheck()]).base_revision == "base"


@pytest.mark.parametrize(
    ("target", "current", "status", "verified"),
    [
        ("target", "target", "pass", True),
        ("target", None, "pass", False),
        ("target", "newer", "incomplete", False),
        ("target", "", "incomplete", False),
        ("", "", "incomplete", False),
    ],
)
def test_report_tells_verified_from_unverified_freshness(
    target: str, current: str | None, status: str, verified: bool
) -> None:
    report = review(replace(REQUEST, target_revision=target), [StaticCheck()], current_revision=current)
    assert (report.status, report.freshness_verified) == (status, verified)


def test_report_built_from_the_original_five_fields_claims_no_base_or_freshness() -> None:
    report = ReviewReport("incomplete", (), ("reason",), "target", ("static",))
    assert (report.target_revision, report.checked_keys) == ("target", ("static",))
    assert (report.base_revision, report.freshness_verified) == ("", False)


@pytest.mark.parametrize("diff", ["not a patch\n", MODIFIED[:-1], MODIFIED + "\\import shop.infra\n"])
def test_unreadable_patch_never_passes(diff: str) -> None:
    report = review(replace(REQUEST, diff=diff), [StaticCheck()], current_revision="target")
    assert (report.status, report.checked_keys) == ("incomplete", ())
    assert any(reason.startswith("patch is not readable") for reason in report.reasons)


def test_checks_also_run_when_the_patch_only_deletes_files() -> None:
    request = replace(REQUEST, diff=DELETED)
    assert review(request, [StaticCheck()]).checked_keys == ("static",)
    assert review(request, [StaticCheck(result=RuntimeError())]).status == "incomplete"


@pytest.mark.parametrize("severity", ["low", "medium", "high", "critical"])
def test_any_valid_issue_requests_changes(severity: str) -> None:
    issue = replace(ISSUE, severity=severity)
    report = review(REQUEST, [found(issue)])
    assert (report.status, report.issues) == ("changes", (issue,))


def test_report_does_not_depend_on_check_or_issue_order() -> None:
    low = replace(ISSUE, severity="low")
    later = replace(ISSUE, line=12)
    critical = replace(ISSUE, severity="critical", line=12)
    first = StaticCheck("a", CheckResult((low, critical)))
    second = StaticCheck("b", CheckResult((later, ISSUE), complete=False, reason="budget"))
    failed = StaticCheck("c", RuntimeError("secret"))
    report = review(REQUEST, [first, second, failed], required=("z", "y"))
    swapped = replace(first, result=CheckResult((critical, low)))
    assert report == review(REQUEST, [failed, second, swapped], required=("y", "z"))
    assert report.issues == (critical, ISSUE, later, low)
    assert (report.status, report.checked_keys) == ("incomplete", ("a",))


@pytest.mark.parametrize(
    "changes",
    [{"diff": ""}, {"truncated": True}, {"base_revision": " "}, {"target_revision": ""}],
)
def test_unusable_request_is_incomplete(changes: dict) -> None:
    report = review(replace(REQUEST, **changes), [found(ISSUE)])
    assert (report.status, report.issues, report.checked_keys) == ("incomplete", (), ())


@pytest.mark.parametrize(
    "checks",
    [
        [],
        [StaticCheck("other")],
        [StaticCheck(), StaticCheck()],
        [StaticCheck(), StaticCheck("")],
        [StaticCheck(), object()],
        [StaticCheck(result=RuntimeError("secret"))],
        [StaticCheck(result=None)],
        [StaticCheck(result=CheckResult(complete=False, reason="budget"))],
        [StaticCheck(result=CheckResult(complete="no"))],
        [StaticCheck(result=CheckResult(issues=None))],
    ],
)
def test_missing_failed_or_partial_checks_are_incomplete(checks: list) -> None:
    report = review(REQUEST, checks, required=("static",))
    assert report.status == "incomplete"
    assert report.reasons
    assert "secret" not in " ".join(report.reasons)


@pytest.mark.parametrize(
    "bad",
    [
        "not an issue",
        replace(ISSUE, severity="blocker"),
        replace(ISSUE, severity=[]),
        replace(ISSUE, rule_id=" "),
        replace(ISSUE, message=""),
        replace(ISSUE, fix=None),
        replace(ISSUE, line="2"),
        replace(ISSUE, line=True),
        replace(ISSUE, line=1),
        replace(ISSUE, line=99),
        replace(ISSUE, file="src/other.py"),
        replace(ISSUE, file="../src/app.py"),
        replace(ISSUE, file="/src/app.py"),
        replace(ISSUE, file=["src/app.py"]),
    ],
)
def test_invalid_issue_is_dropped_and_blocks_the_verdict(bad: object) -> None:
    report = review(REQUEST, [found(bad, ISSUE)])
    assert (report.status, report.issues, report.checked_keys) == ("incomplete", (ISSUE,), ())


def test_duplicate_issues_are_reported_once_and_block_the_verdict() -> None:
    for checks in ([found(ISSUE, ISSUE)], [found(ISSUE), replace(found(ISSUE), key="second")]):
        report = review(REQUEST, checks)
        assert (report.status, report.issues) == ("incomplete", (ISSUE,))


def test_distinct_findings_on_one_line_are_not_duplicates() -> None:
    assert review(REQUEST, [found(ISSUE, replace(ISSUE, message="Other"))]).status == "changes"


def test_public_values_are_frozen() -> None:
    for value in (REQUEST, ISSUE, CheckResult(), review(REQUEST, [StaticCheck()])):
        with pytest.raises(FrozenInstanceError):
            setattr(value, next(iter(value.__dataclass_fields__)), "changed")
