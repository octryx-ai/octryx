"""What a change view shows of a file: no secret on either side, no unsafe path, and never more than its bounds."""

from __future__ import annotations

import pytest

from app.services.workflow_runs import change_view_files
from app.services.workflow_runs.change_view_files import LineBudget, files_of_patch, files_view, safe_path

BODY = "QUJD" * 16  # shaped like one line of a key, and none
BEGIN, END = ("-----" + word + " PRIVATE KEY-----" for word in ("BEGIN", "END"))


def _patch(path: str, body: list[str]) -> str:
    old = sum(line[0] != "+" for line in body)
    new = sum(line[0] != "-" for line in body)
    return "\n".join([f"diff --git a/{path} b/{path}", f"--- a/{path}", f"+++ b/{path}",
                      f"@@ -1,{old} +1,{new} @@", *body, ""])


def _shown(path: str, body: list[str]) -> list[str]:
    view = files_view(tuple(files_of_patch(_patch(path, body)) or ()), LineBudget())
    return [line["text"] for hunk in view["files"][0]["hunks"] for line in hunk["lines"]]


def test_a_removed_end_marker_does_not_open_the_added_key():
    shown = _shown("notes.txt", [f" {BEGIN}", "-oldpart", f"-{END}", "+newpart", f"+{END}", " after"])
    assert shown == ["[redacted]"] * 5 + ["after"]


def test_a_hunk_that_starts_inside_a_key_shows_none_of_it():
    assert _shown("notes.txt", [" shortstart", f"-{END}", f"+{END}", " after"]) == ["[redacted]"] * 3 + ["after"]
    assert _shown("notes.txt", [f"-{BODY}", f"+{BODY}", " tail99==", " plain words"]) \
        == ["[redacted]"] * 3 + ["plain words"]


def test_known_tokens_and_configured_secrets_are_hidden_and_code_stays():
    token = "ghp_" + "a1B2" * 9
    shown = _shown("deploy.yaml", ["-password: before-value", "+password: after-value", f"+note: {token}", " port: 80"])
    assert not any(secret in "\n".join(shown) for secret in ("before-value", "after-value", token))
    assert shown[-1] == "port: 80"


def _headed(path: str, heading: str, body: list[str]) -> tuple[str, list[str]]:
    patch = _patch(path, body).replace(" @@\n", f" @@ {heading}\n", 1)
    hunk = files_view(tuple(files_of_patch(patch) or ()), LineBudget())["files"][0]["hunks"][0]
    return hunk["heading"], [line["text"] for line in hunk["lines"]]


@pytest.mark.parametrize(("path", "heading", "shown"), [
    ("notes.txt", BODY, "[redacted]"),
    ("notes.txt", "Tail99==", "[redacted]"),
    ("notes.txt", f"key = {BEGIN}", "[redacted]"),
    ("deploy.yaml", "password: several plain words", "password: [redacted]"),
    ("app.py", "URL = 'postgres://reader:" + "x" * 55, "URL ="),  # git cut it before the host
    ("app.py", "def total(items):", "def total(items):"),
    ("notes.txt", "Overview", "Overview"),
])
def test_a_heading_is_redacted_like_a_line_and_hides_no_other_line(path, heading, shown):
    assert _headed(path, heading, [" 1.", "-2.", "+3."]) == (shown, ["1.", "2.", "3."])


def test_a_heading_and_its_lines_are_judged_together():
    assert _headed("notes.txt", "shortstart", [" part", f"-{END}", f"+{END}", " 1."]) \
        == ("[redacted]", ["[redacted]"] * 3 + ["1."])
    heading, shown = _headed("deploy.yaml", "password: |", ["-  before words", "+  after words", " port: 80"])
    assert heading == "password: [redacted]"
    assert not any(word in "\n".join(shown) for word in ("before", "after", "words")) and shown[-1] == "port: 80"


@pytest.mark.parametrize("path", ["../up.py", "/etc/hosts", "a/../b", "a//b", "C:/x", "a\\b", "a\nb", "", "a\ufffd"])
def test_an_unsafe_path_is_refused(path):
    assert not safe_path(path)


def test_an_unsafe_path_is_listed_without_its_name_or_content():
    file = files_view(tuple(files_of_patch(_patch("../../secret.py", ["-a", "+b"])) or ()), LineBudget())["files"][0]
    assert (file["old_path"], file["new_path"], file["withheld"], file["hunks"]) == (None, None, "unsafe_path", [])


def test_a_listed_path_is_shown_without_its_secret():
    token = "ghp_" + "a1B2" * 9
    patch = _patch(f"docs/{token}/a.txt", ["-a", "+b"]) + _patch("docs/plain.txt", ["-a", "+b"])
    secret, plain = files_view(tuple(files_of_patch(patch) or ()), LineBudget())["files"]
    for label in (secret["old_path"], secret["new_path"]):
        assert label and token not in label
    assert (plain["old_path"], plain["new_path"]) == ("docs/plain.txt", "docs/plain.txt")


def test_a_long_change_is_cut_and_says_so(monkeypatch):
    monkeypatch.setattr(change_view_files, "MAX_FILE_LINES", 3)
    patch = _patch("a.py", [f"+line {index}" for index in range(5)]) + _patch("b.py", ["-x", "+y"]) \
        + _patch("c.py", ["-x", "+y"])
    view = files_view(tuple(files_of_patch(patch) or ()), LineBudget(5))
    first, second, third = view["files"]
    assert (len(first["hunks"][0]["lines"]), first["truncated"], first["additions"]) == (3, True, 5)
    assert (second["truncated"], second["withheld"]) == (False, None)
    assert (third["withheld"], third["hunks"], third["additions"]) == ("view_limit", [], 1)


def test_a_minified_line_is_not_shown():
    long = "x" * (change_view_files.MAX_SOURCE_LINE_CHARS + 1)
    view = files_view(tuple(files_of_patch(_patch("a.js", [f"+{long}"])) or ()), LineBudget())
    line = view["files"][0]["hunks"][0]["lines"][0]
    assert (line["text"], line["truncated"]) == ("", True)
