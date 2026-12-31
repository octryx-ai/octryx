"""Review checks the host passes to a review: run by ``octryx_review.engine``, applied to the settled verdict."""

from __future__ import annotations

import asyncio
import hashlib
import logging
import re
from collections import Counter
from collections.abc import Awaitable, Callable
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path
from typing import Any

from octryx_review.engine import Issue, ReviewCheck, ReviewReport, ReviewRequest, added_lines, review
from sqlalchemy.ext.asyncio import AsyncSession

from ....models import WorkflowRun
from .. import safe_git
from .call_inputs import _working_copy
from .convergence import FIXED, NOT_FIXED, Settled
from .verdict import BLOCKING_SEVERITIES, SEVERITIES, VERDICT_CHANGES, VERDICT_PASS, Finding, finding_from

logger = logging.getLogger(__name__)

CHECKS_KEY = "review_checks"
CHECKS_INCOMPLETE = "review_checks_incomplete"
# Upper case: a follow-up answer's ids are read in upper case (``convergence``).
_CHECK_ID = re.compile(r"^C[0-9A-F]{8}$")
# How ``_finding`` writes a check's finding: it marks one that kept the reviewer's id.
_CHECK_TEXT = re.compile(r"^\[[^\]]+\] ")
# Fixed prefixes and no renames: the repository's own configuration must not change what a check reads.
_PATCH = (*safe_git.DIFF, "--no-renames", "--src-prefix=a/", "--dst-prefix=b/", "--submodule=short")


@dataclass(frozen=True, slots=True)
class ReviewChecks:

    checks: tuple[ReviewCheck, ...] = ()
    required: tuple[str, ...] = ()
    expected_revision: str | None = None
    base_revision: str | None = None


# Asked after the reviewer answered, so the expected revision is the current one; it must not commit. ``None``: no
# checks for this run.
ReviewChecksFactory = Callable[[AsyncSession, WorkflowRun], Awaitable[ReviewChecks | None]]


@dataclass(frozen=True, slots=True)
class CheckedReview:
    report: ReviewReport
    found: tuple[tuple[str, Issue], ...] = ()
    whole_change: bool = False
    equal: dict[str, int] = field(default_factory=dict)

    @property
    def proves_absence(self) -> bool:
        return self.report.status != "incomplete" and self.whole_change

    def reason(self) -> str:
        return withheld_reason({CHECKS_KEY: self.to_dict()})

    def to_dict(self) -> dict[str, Any]:
        return {"status": self.report.status, "reasons": list(self.report.reasons),
                "checked": list(self.report.checked_keys), "base_revision": self.report.base_revision,
                "target_revision": self.report.target_revision, "freshness_verified": self.report.freshness_verified,
                "issues": [{**asdict(issue), "check_id": ident, "equal": self.equal.get(ident, 1)}
                           for ident, issue in self.found]}


def is_check_finding(ident: Any) -> bool:
    return isinstance(ident, str) and _CHECK_ID.match(ident) is not None


def from_a_check(finding: dict[str, Any]) -> bool:
    # Also one that kept the reviewer's id: its text is the check's.
    return is_check_finding(finding.get("id")) or _CHECK_TEXT.match(str(finding.get("fix") or "")) is not None


def withheld_reason(review: dict[str, Any]) -> str:
    # Whatever the review found: an ignored finding must not leave a pass that a required check never gave.
    checks = dict(review.get(CHECKS_KEY) or {})
    if checks.get("status") != "incomplete":
        return ""
    return f"{CHECKS_INCOMPLETE}: {'; '.join(checks.get('reasons') or [])}"


def check_of(review: dict[str, Any], finding: dict[str, Any]) -> dict[str, Any] | None:
    # By place and text: a finding can keep an earlier pass's id while the check counts its equal ones anew.
    place = (finding.get("file"), finding.get("line"), finding.get("fix"))
    for item in dict(review.get(CHECKS_KEY) or {}).get("issues") or []:
        if (item["file"], item["line"], _text(item["rule_id"], item["message"], item["fix"])) == place:
            return {"id": item["check_id"], "equal": item.get("equal")}
    return None


async def run_review_checks(db: AsyncSession, run: WorkflowRun, reviewed: Any,
                            factory: ReviewChecksFactory | None) -> CheckedReview | None:
    if factory is None:
        return None
    run_id = run.id
    try:
        async with db.begin_nested():  # a failed statement must not break the transaction that records the pause
            configured = await factory(db, run)
    except Exception:
        # Host code may fail in any way. The run must pause with a reason: an escaping error would ask the paid model
        # again on every retry.
        logger.warning("workflow_run.review_checks_unavailable run_id=%s", run_id)
        reasons = ("the configured checks could not be loaded",)
        return CheckedReview(ReviewReport("incomplete", (), reasons, reviewed.tree, ()))
    if configured is None or not (configured.checks or configured.required):
        return None
    root = await _working_copy(db, run)
    own_base = _change_base(run)
    request = await _request(reviewed, root, configured.base_revision or own_base)
    expected = configured.expected_revision
    if expected is not None and root is not None:
        expected = await safe_git.tree_of(root, expected) or expected
    # In a thread: a check is synchronous and may take its time.
    report = await asyncio.to_thread(review, request, configured.checks, required=configured.required,
                                     current_revision=expected)
    lines = added_lines(request.diff) if report.issues else {}
    found, equal = _identified(report.issues, lines)
    return CheckedReview(report, found, await _covers(root, request.base_revision, own_base), equal)


def _change_base(run: WorkflowRun) -> str:
    # An incremental pull request pass moves ``base_sha`` to the last reviewed head: checks still read the whole change.
    context = dict(run.context or {})
    merge_base = str(dict(context.get("pr_review") or {}).get("merge_base") or "")
    return merge_base or str(context.get("base_sha") or "") or "HEAD"


async def _covers(root: Path | None, base: str, own_base: str) -> bool:
    return root is not None and (await safe_git.git(root, "merge-base", "--is-ancestor", base, own_base))[0] == 0


async def _request(reviewed: Any, root: Path | None, base: str) -> ReviewRequest:
    diff, truncated = reviewed.diff, False
    if root is not None and reviewed.tree:
        # The complete patch of the reviewed tree: the reviewer's text shows lockfiles and binary files as one line.
        code, commit, _err = await safe_git.git(root, "rev-parse", "--verify", "--quiet", f"{base}^{{commit}}")
        base = commit.strip() if code == 0 else base
        code, patch, _err = await safe_git.git(root, *_PATCH, base, reviewed.tree)
        diff, truncated = (patch, False) if code == 0 else ("", True)
    evidence = (reviewed.map_facts,) if reviewed.map_facts else ()
    return ReviewRequest(base, reviewed.tree, diff, task=reviewed.frame or reviewed.task, evidence=evidence,
                         truncated=truncated)


def checks_gate(settled: Settled, checked: CheckedReview | None, previous: tuple[Finding, ...] = ()) -> Settled:
    # The checks decide about their own findings: the reviewer's answer neither closes nor keeps one.
    if checked is None:
        return settled
    before = {item.id: item for item in previous}
    current = {ident: _finding(ident, issue) for ident, issue in checked.found}
    opened = [(item, before.get(item.id, item)) for item in settled.verdict.findings]
    closed = [(raw, before.get(str(raw.get("id") or "")) or finding_from(raw)) for raw in settled.dropped]
    matched = _assigned([known for _item, known in (*opened, *closed)], checked.found, current)
    kept: list[Finding] = []
    dropped: list[dict[str, Any]] = []
    said: dict[str, tuple[str, str]] = {}
    for index, (item, known) in enumerate((*opened, *closed)):
        if index in matched:
            merged = _merged(current[matched[index]], known, carried=known.id in before)
            current[matched[index]] = merged
            said[merged.id] = (NOT_FIXED, "The check still reports it.")
        elif _of_a_check(known, before) and not checked.proves_absence:
            kept.append(known)
            said[known.id] = (NOT_FIXED, "The checks did not prove it fixed.")
        elif known is not None and is_check_finding(known.id):
            dropped.append({**known.to_dict(), "dropped": FIXED})
            said[known.id] = (FIXED, "The check no longer reports it.")
        elif index < len(opened):
            kept.append(item)
        else:
            dropped.append(item)
    findings = (*kept, *current.values())
    blocking = any(item.severity in BLOCKING_SEVERITIES for item in findings)
    answers = tuple({"id": item["id"], "status": said[item["id"]][0], "evidence": said[item["id"]][1]}
                    if item["id"] in said else item for item in settled.answers)
    return replace(settled, answers=answers, dropped=tuple(dropped), verdict=replace(
        settled.verdict, findings=findings, verdict=VERDICT_CHANGES if blocking else VERDICT_PASS))


def _of_a_check(known: Finding | None, before: dict[str, Finding]) -> bool:
    return known is not None and (is_check_finding(known.id) or (
        known.id in before and _CHECK_TEXT.match(known.fix) is not None))


def _assigned(known: list[Finding | None], found: tuple[tuple[str, Issue], ...],
              current: dict[str, Finding]) -> dict[int, str]:
    # Each check finding goes to one earlier finding at most: by id first, then by text to the nearest line.
    matched = {index: item.id for index, item in enumerate(known) if item is not None and item.id in current}
    pairs = sorted((abs(item.line - issue.line), index, ident) for index, item in enumerate(known)
                   for ident, issue in found
                   if item is not None and index not in matched and _same(item, current[ident], issue))
    for _distance, index, ident in pairs:
        if index not in matched and ident not in matched.values():
            matched[index] = ident
    return matched


def _identified(issues: tuple[Issue, ...],
                lines: dict[str, dict[int, str]]) -> tuple[tuple[tuple[str, Issue], ...], dict[str, int]]:
    # Stable while lines move: a pull request finds a finding's thread, and an ignored finding, by its id. Equal
    # findings differ by their order only, so their number is kept: when it changes, an id may name another one.
    seen: Counter[tuple[str, ...]] = Counter()
    found, names = [], {}
    for issue in sorted(issues, key=lambda item: (item.file, item.line)):
        name = (issue.rule_id, issue.file, issue.message, lines.get(issue.file, {}).get(issue.line, "").strip())
        seen[name] += 1
        digest = hashlib.sha256("\0".join((*name, str(seen[name]))).encode()).hexdigest()
        ident = f"C{digest[:8].upper()}"
        found.append((ident, issue))
        names[ident] = name
    return tuple(found), {ident: seen[name] for ident, name in names.items()}


def _finding(ident: str, issue: Issue) -> Finding:
    severity = "high" if issue.severity == "critical" else issue.severity  # the workflow's scale ends at high
    return Finding(severity, issue.file, issue.line, _text(issue.rule_id, issue.message, issue.fix), ident)


def _text(rule_id: str, message: str, fix: str) -> str:
    return f"[{rule_id}] {message.strip()}" + (f" Fix: {fix.strip()}" if fix.strip() else "")


def _same(item: Finding, finding: Finding, issue: Issue) -> bool:
    if item.file != finding.file:
        return False
    texts = {_words(text) for text in (issue.message, issue.fix, finding.fix) if text.strip()}
    return item.fix == finding.fix or (item.line == finding.line and _words(item.fix) in texts)


def _words(text: str) -> str:
    return " ".join(text.lower().split()).rstrip(".")


def _merged(finding: Finding, known: Finding, *, carried: bool) -> Finding:
    # An earlier finding keeps its id, so its open thread stays with it; a new one takes the check's.
    worst = min(finding.severity, known.severity, key=SEVERITIES.index)
    here = known.line == finding.line
    return replace(finding, id=known.id if carried else finding.id, replies=known.replies,
                   severity=finding.severity if is_check_finding(known.id) else worst,
                   suggestion=known.suggestion if here else "", start_line=known.start_line if here else 0)


__all__ = ["CHECKS_INCOMPLETE", "CHECKS_KEY", "CheckedReview", "ReviewChecks", "ReviewChecksFactory", "check_of",
           "checks_gate", "from_a_check", "is_check_finding", "run_review_checks", "withheld_reason"]
