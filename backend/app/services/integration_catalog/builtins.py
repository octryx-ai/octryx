"""The review checks Octryx ships as catalog integrations. They read the patch only and call no model."""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Final

from octryx_plugins.integrations import IntegrationManifest, Setting
from octryx_review.engine import CheckResult, Issue, ReviewRequest, added_lines

from ..workflow_runs.protected_paths import fold, is_test_path

_VERSION: Final = "1.0.0"
_IN_TESTS = Setting("enabled_in_tests", "boolean", "Check test files too", True)

CONFLICT_MARKERS = IntegrationManifest(
    "octryx.conflict-markers", "Conflict markers", _VERSION, ("review.check",), ("review.diff.read",), (_IN_TESTS,),
    "Reports merge conflict markers in added lines. A finding stops the review from passing.")
TRAILING_WHITESPACE = IntegrationManifest(
    "octryx.trailing-whitespace", "Trailing whitespace", _VERSION, ("review.check",), ("review.diff.read",),
    (_IN_TESTS,), "Notes files with whitespace at the end of added lines. A finding is advice and blocks nothing.")

# As git writes them: seven characters, then a space or the end of the line.
_MARKER = re.compile(r"(<{7}|\|{7}|>{7})(?:\s|$)")


def _added(request: ReviewRequest, *, in_tests: bool) -> Iterator[tuple[str, dict[int, str]]]:
    for path, lines in added_lines(request.diff).items():
        if in_tests or not is_test_path(fold(path)):
            yield path, lines


def _conflicts(lines: dict[int, str]) -> Iterator[int]:
    # One finding per conflict. "=======" alone is no evidence: it also underlines headings.
    inside = False
    for number, text in sorted(lines.items()):
        if (match := _MARKER.match(text)) is None:
            continue
        kind = match[1][0]
        if kind == "<" or not inside:
            yield number
        inside = kind == "<" or (inside and kind != ">")


@dataclass(frozen=True, slots=True)
class ConflictMarkers:
    enabled_in_tests: bool
    key: str = CONFLICT_MARKERS.key

    def check(self, request: ReviewRequest) -> CheckResult:
        return CheckResult(tuple(
            Issue(self.key, "high", path, number, "Unresolved merge conflict marker.",
                  "Resolve the conflict and remove its markers.")
            for path, lines in _added(request, in_tests=self.enabled_in_tests) for number in _conflicts(lines)))


@dataclass(frozen=True, slots=True)
class TrailingWhitespace:
    enabled_in_tests: bool
    key: str = TRAILING_WHITESPACE.key

    def check(self, request: ReviewRequest) -> CheckResult:
        issues = []
        for path, lines in _added(request, in_tests=self.enabled_in_tests):
            found = [number for number, text in lines.items() if text.removesuffix("\r").endswith((" ", "\t"))]
            if found:  # one note per file: a note per line would bury the other findings
                issues.append(Issue(self.key, "low", path, min(found), "Added lines end with whitespace.",
                                    "Remove the trailing whitespace from the added lines of this file."))
        return CheckResult(tuple(issues))


__all__ = ["CONFLICT_MARKERS", "TRAILING_WHITESPACE", "ConflictMarkers", "TrailingWhitespace"]
