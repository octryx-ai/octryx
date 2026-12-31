"""Run explicit review checks over one Git patch and aggregate a fail-closed verdict."""

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal, Protocol

from .patch import added_lines

__all__ = ["CheckResult", "Issue", "ReviewCheck", "ReviewReport", "ReviewRequest", "added_lines", "review"]

type _Added = dict[str, dict[int, str]]
_SEVERITIES = ("critical", "high", "medium", "low")


@dataclass(frozen=True)
class ReviewRequest:
    """The exact change under review; `diff` is unmodified `git diff` output.

    Name resolved commits or trees: revisions are compared as text, so a moving name like
    `HEAD` would always look current.
    """

    base_revision: str
    target_revision: str
    diff: str
    task: str = ""
    evidence: tuple[str, ...] = ()
    truncated: bool = False


@dataclass(frozen=True)
class Issue:
    """One finding on a line the patch added; `line` counts in the target file."""

    rule_id: str
    severity: str
    file: str
    line: int
    message: str
    fix: str


@dataclass(frozen=True)
class CheckResult:
    """What one check found, and whether it covered the whole request."""

    issues: tuple[Issue, ...] = ()
    complete: bool = True
    reason: str = ""


class ReviewCheck(Protocol):
    """A check the caller passes to `review`; no registration is involved."""

    @property
    def key(self) -> str: ...

    def check(self, request: ReviewRequest) -> CheckResult: ...


@dataclass(frozen=True)
class ReviewReport:
    """The verdict on the change from `base_revision` to `target_revision`.

    `checked_keys` lists only checks that completed with valid findings. `freshness_verified`
    says that the target matched the current revision the caller gave. A report built without
    the last two fields claims neither a base nor freshness.
    """

    status: Literal["pass", "changes", "incomplete"]
    issues: tuple[Issue, ...]
    reasons: tuple[str, ...]
    target_revision: str
    checked_keys: tuple[str, ...]
    base_revision: str = ""
    freshness_verified: bool = False


def review(
    request: ReviewRequest,
    checks: Iterable[ReviewCheck],
    *,
    required: tuple[str, ...] = (),
    current_revision: str | None = None,
) -> ReviewReport:
    """Run the given checks; anything unproven makes the report incomplete.

    An unusable or stale request runs no check. Without `current_revision` the report can
    still pass, but `freshness_verified` stays false. Any valid issue, whatever its severity,
    requests changes.
    """
    named = [(_key(check), check) for check in checks]
    keys = Counter(key for key, _ in named)
    reasons, added = _request_problems(request, current_revision)
    reasons += [f"duplicate check key: {key!r}" for key, count in keys.items() if count > 1]
    reasons += [f"required check is missing: {key!r}" for key in required if key not in keys]
    if not named:
        reasons.append("no checks were given")
    if "" in keys:
        reasons.append("a check has no valid key")
    issues: Counter[Issue] = Counter()
    checked: list[str] = []
    for key, check in named if added is not None else ():
        valid, problems = _run(check, request, added)
        issues.update(valid)
        reasons += [f"check {key!r}: {problem}" for problem in problems]
        if key and not problems and keys[key] == 1:
            checked.append(key)
    reasons += [f"duplicate issue: {i.rule_id} at {i.file}:{i.line}" for i, count in issues.items() if count > 1]
    ordered = sorted(issues, key=lambda i: (_SEVERITIES.index(i.severity), i.file, i.line, i.rule_id, i.message, i.fix))
    return ReviewReport(
        status="incomplete" if reasons else "changes" if issues else "pass",
        issues=tuple(ordered),
        reasons=tuple(sorted(set(reasons))),
        target_revision=request.target_revision,
        checked_keys=tuple(sorted(checked)),
        base_revision=request.base_revision,
        freshness_verified=bool(request.target_revision.strip()) and current_revision == request.target_revision,
    )


def _request_problems(request: ReviewRequest, current: str | None) -> tuple[list[str], _Added | None]:
    """Return blocking problems, or the added lines when there are none."""
    problems: list[str] = []
    if not request.base_revision.strip() or not request.target_revision.strip():
        problems.append("base and target revision are required")
    if current is not None and current != request.target_revision:
        problems.append("target revision is stale")
    if request.truncated:
        problems.append("patch is truncated")
    if not request.diff:
        problems.append("patch is empty")
    try:
        added = added_lines(request.diff)
    except ValueError as error:
        return [*problems, f"patch is not readable: {error}"], None
    return problems, None if problems else added


def _key(check: ReviewCheck) -> str:
    key = getattr(check, "key", None)
    return key if isinstance(key, str) and key.strip() else ""


def _run(check: ReviewCheck, request: ReviewRequest, added: _Added) -> tuple[list[Issue], list[str]]:
    try:
        result = check.check(request)
    except Exception as error:  # A failing check must block the verdict, not the report.
        return [], [f"failed with {type(error).__name__}"]
    if not isinstance(result, CheckResult) or not isinstance(result.issues, tuple):
        return [], ["returned an invalid result"]
    problems = [] if result.complete is True else [f"incomplete: {result.reason or 'no reason given'}"]
    found = [(issue, _issue_problem(issue, added)) for issue in result.issues]
    problems += [f"invalid issue: {problem}" for _, problem in found if problem]
    return [issue for issue, problem in found if not problem], problems


def _issue_problem(issue: object, added: _Added) -> str:
    if not isinstance(issue, Issue):
        return "not an Issue"
    texts = (issue.rule_id, issue.message, issue.file, issue.severity, issue.fix)
    if not all(isinstance(text, str) for text in texts) or type(issue.line) is not int:
        return "wrong field type"
    if not issue.rule_id.strip() or not issue.message.strip():
        return "rule and message are required"
    if issue.severity not in _SEVERITIES:
        return f"unknown severity {issue.severity!r}"
    if issue.file not in added:
        return f"file is not part of the patch: {issue.file!r}"
    if issue.line not in added[issue.file]:
        return f"line was not added by the patch: {issue.file}:{issue.line}"
    return ""
