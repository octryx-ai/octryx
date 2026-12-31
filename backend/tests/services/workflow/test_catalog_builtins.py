"""The built-in catalog checks read only added lines, and their settings decide about test files."""

from __future__ import annotations

import subprocess

import pytest
from octryx_review.engine import ReviewRequest, review

from app.services.integration_catalog import registry

CONFLICTS, WHITESPACE = "octryx.conflict-markers", "octryx.trailing-whitespace"
OURS, BASE, SPLIT, THEIRS = "<" * 7 + " ours", "|" * 7 + " base", "=" * 7, ">" * 7 + " theirs"


def _patch(root, files: dict[str, bytes], before: dict[str, bytes] | None = None) -> str:
    def git(*args):
        return subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t", "-c", "core.autocrlf=false", *args],
                              cwd=root, check=True, capture_output=True).stdout

    git("init", "-q")
    for step in (before or {}, files):
        for name, content in step.items():
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).write_bytes(content)
        git("add", "-A")
        git("commit", "-q", "--allow-empty", "-m", "step")
    return git("diff", "--no-renames", "HEAD~1", "HEAD").decode()


def _found(key, diff, **settings):
    check = registry.review_check(key, settings)
    report = review(ReviewRequest("base", "target", diff), (check,), required=(key,))
    assert report.reasons == ()
    return [(issue.severity, issue.file, issue.line) for issue in report.issues]


def _text(*lines: str) -> bytes:
    return ("\n".join(lines) + "\n").encode()


def test_each_unresolved_conflict_is_one_high_finding_at_its_start(tmp_path):
    code = _text("a = 1", OURS, "b = 1", BASE, "b = 0", SPLIT, "b = 2", THEIRS, "c = 3", OURS, SPLIT, THEIRS)
    diff = _patch(tmp_path, {"app/code.py": code})
    assert _found(CONFLICTS, diff) == [("high", "app/code.py", 2), ("high", "app/code.py", 10)]


@pytest.mark.parametrize("marker", [BASE, THEIRS, "<" * 7, ">" * 7 + "\r"])
def test_a_marker_left_behind_alone_is_found(tmp_path, marker):
    assert _found(CONFLICTS, _patch(tmp_path, {"code.py": _text("a = 1", marker)})) == [("high", "code.py", 2)]


@pytest.mark.parametrize("line", [SPLIT, "=" * 20, "<" * 8 + " ours", " " + OURS, "x " + THEIRS, "<" * 7 + "ours"])
def test_headings_and_similar_text_are_not_conflicts(tmp_path, line):
    assert _found(CONFLICTS, _patch(tmp_path, {"README.rst": _text("Title", line)})) == []


@pytest.mark.parametrize("line", [b"x = 1 ", b"x = 1\t", b"   ", b"x = 1 \r"])
def test_trailing_whitespace_is_one_low_finding_per_file(tmp_path, line):
    diff = _patch(tmp_path, {"code.py": b"a = 1\n" + line + b"\n" + line + b"\n", "clean.py": b"b = 1\r\n\n"})
    assert _found(WHITESPACE, diff) == [("low", "code.py", 2)]


@pytest.mark.parametrize(("key", "line"), [(CONFLICTS, OURS), (WHITESPACE, "x = 1 ")])
def test_test_files_are_checked_unless_the_workspace_turned_that_off(tmp_path, key, line):
    diff = _patch(tmp_path, {"tests/data.txt": _text(line), "app/code.py": _text(line)})
    assert [name for _severity, name, _line in _found(key, diff)] == ["app/code.py", "tests/data.txt"]
    assert [name for _severity, name, _line in _found(key, diff, enabled_in_tests=False)] == ["app/code.py"]


@pytest.mark.parametrize(("key", "line"), [(CONFLICTS, OURS), (WHITESPACE, "x = 1 ")])
def test_lines_the_change_did_not_add_are_not_reported(tmp_path, key, line):
    diff = _patch(tmp_path, {"code.py": _text(line, "b = 2")}, before={"code.py": _text(line)})
    assert _found(key, diff) == []
