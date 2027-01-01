"""Contract tests for reading the added lines out of `git diff` output."""

import pytest
from octryx_review import engine
from octryx_review.patch import added_lines

NO_NEWLINE = "\\ No newline at end of file\n"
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
CREATED = f"""\
diff --git a/docs/my notes.md b/docs/my notes.md
new file mode 100644
index 0000000..3333333
--- /dev/null
+++ b/docs/my notes.md\t
@@ -0,0 +1,2 @@
+first
+last
{NO_NEWLINE}"""
DELETED = """\
diff --git a/gone.py b/gone.py
deleted file mode 100644
index 4444444..0000000
--- a/gone.py
+++ /dev/null
@@ -1 +0,0 @@
--- dashes
"""
RENAMED = f"""\
diff --git a/old name.py b/pkg/new.py
similarity index 80%
rename from old name.py
rename to pkg/new.py
index 5555555..6666666 100644
--- a/old name.py\t
+++ b/pkg/new.py
@@ -4 +4 @@
-a
{NO_NEWLINE}+b
{NO_NEWLINE}"""
QUOTED = """\
diff --git "a/\\303\\244 \\"q\\".py" "b/\\303\\244 \\"q\\".py"
index 1111111..2222222 100644
--- "a/\\303\\244 \\"q\\".py"
+++ "b/\\303\\244 \\"q\\".py"
@@ -0,0 +1 @@
+x
"""
MODE_ONLY = """\
diff --git a/run.sh b/run.sh
old mode 100644
new mode 100755
"""
PURE_RENAME = """\
diff --git a/one.py b/two.py
similarity index 100%
rename from one.py
rename to two.py
"""
EMPTY_FILE = """\
diff --git a/empty.py b/empty.py
new file mode 100644
index 0000000..e69de29
"""
BINARY = """\
diff --git a/logo.png b/logo.png
index 1111111..2222222 100644
Binary files a/logo.png and b/logo.png differ
"""


def hunk(body: str, ranges: str = "-1,2 +1,2") -> str:
    return MODIFIED[: MODIFIED.index("@@")] + f"@@ {ranges} @@\n{body}"


def test_engine_exposes_the_same_function() -> None:
    assert engine.added_lines is added_lines


def test_multi_file_patch_maps_added_lines_to_target_line_numbers() -> None:
    diff = MODIFIED + CREATED + DELETED + RENAMED + QUOTED + MODE_ONLY + PURE_RENAME + EMPTY_FILE
    assert added_lines(diff) == {
        "src/app.py": {2: "new = 1", 3: "++ counter", 12: "added()"},
        "docs/my notes.md": {1: "first", 2: "last"},
        "pkg/new.py": {4: "b"},
        'ä "q".py': {1: "x"},
        "run.sh": {},
        "two.py": {},
        "empty.py": {},
    }


def test_only_newlines_separate_patch_lines() -> None:
    diff = MODIFIED.replace("+new = 1", "+new\u2028 = \x0c1\r")
    assert added_lines(diff)["src/app.py"][2] == "new\u2028 = \x0c1\r"


def test_file_replaced_by_another_type_is_one_target_file() -> None:
    created = CREATED.replace("docs/my notes.md\t", "gone.py").replace("docs/my notes.md", "gone.py")
    assert added_lines(DELETED + created) == {"gone.py": {1: "first", 2: "last"}}


def test_blank_context_line_without_marker_is_accepted() -> None:
    assert added_lines(MODIFIED.replace("\n keep\n", "\n\n"))["src/app.py"][12] == "added()"


@pytest.mark.parametrize(
    ("body", "added"),
    [
        (f" a\n-b\n{NO_NEWLINE}+b\n", {2: "b"}),
        (f" a\n-b\n+b\n{NO_NEWLINE}", {2: "b"}),
        (f" a\n-b\n{NO_NEWLINE}+c\n{NO_NEWLINE}", {2: "c"}),
        (f"-a\n+c\n b\n{NO_NEWLINE}", {1: "c"}),
    ],
)
def test_missing_final_newline_is_accepted_on_each_side(body: str, added: dict[int, str]) -> None:
    assert added_lines(hunk(body) + DELETED) == {"src/app.py": added}


@pytest.mark.parametrize(
    "diff",
    [
        hunk("+x\n\\import shop.infra\n+y\n", "-0,0 +1,2"),
        hunk("+x\n+y\n\\import shop.infra\n", "-0,0 +1,2"),
        hunk("+x\n+y\n\\ import shop.infra\n", "-0,0 +1,2"),
        hunk(f"+x\n{NO_NEWLINE}+y\n", "-0,0 +1,2"),
        hunk(f"-a\n{NO_NEWLINE}-b\n+c\n+d\n"),
        hunk(f" a\n{NO_NEWLINE}-b\n+c\n"),
        hunk(f" a\n{NO_NEWLINE}+b\n", "-1 +1,2"),
        hunk(f"{NO_NEWLINE} a\n-b\n+c\n"),
        hunk(f" a\n-b\n{NO_NEWLINE * 2}+c\n"),
        hunk(f" a\n-b\n+c\n{NO_NEWLINE * 2}"),
        hunk(f" a\n-b\n{NO_NEWLINE}+c\n@@ -5 +5 @@\n-x\n+y\n"),
        hunk(f" a\n-b\n+c\n{NO_NEWLINE}@@ -5 +5 @@\n-x\n+y\n"),
        MODE_ONLY + NO_NEWLINE,
    ],
)
def test_misplaced_or_invented_no_newline_marker_is_rejected(diff: str) -> None:
    with pytest.raises(ValueError):
        added_lines(diff)


def test_every_cut_inside_a_content_patch_is_rejected() -> None:
    second_hunk = MODIFIED.index("@@ -10,2")
    for diff in (MODIFIED, CREATED, DELETED, RENAMED, QUOTED, PURE_RENAME, EMPTY_FILE):
        marker = diff.find(NO_NEWLINE, diff.rfind("\n+"))
        # A cut at one of these boundaries leaves a well-formed patch; `truncated` covers it.
        boundaries = {second_hunk} if diff == MODIFIED else {marker}
        for end in range(1, len(diff)):
            if end not in boundaries:
                with pytest.raises(ValueError):
                    added_lines(diff[:end])


@pytest.mark.parametrize(
    "diff",
    [
        "not a patch\n",
        "Subject: mail\n\n" + MODIFIED,
        MODIFIED + "trailing\n",
        MODIFIED + MODIFIED,
        BINARY,
        MODIFIED.replace("diff --git", "diff --cc"),
        MODIFIED.replace("+++ b/src/app.py", "+++ b/src/other.py"),
        MODIFIED.replace("--- a/src/app.py", "--- /dev/null"),
        MODIFIED.replace("a/src", "src").replace("b/src", "src"),
        MODIFIED.replace("-1,3 +1,4", "-1,3 +1,3"),
        MODIFIED.replace("-1,3 +1,4", "-1,4 +1,5"),
        MODIFIED.replace("-10,2 +11,3", "-10,2 +15,3"),
        MODIFIED.replace("-10,2 +11,3", "-2,2 +3,3"),
        MODIFIED.replace("src/app.py", "../app.py"),
        MODIFIED.replace("src/app.py", "/etc/app.py"),
        MODIFIED.replace("src/app.py", ".git/config"),
        QUOTED.replace("\\303\\244", "\\303"),
        QUOTED.replace("\\303\\244", "a\\\\b"),
        QUOTED.replace("\\303\\244", "\\q"),
    ],
)
def test_unintelligible_patch_is_rejected(diff: str) -> None:
    with pytest.raises(ValueError):
        added_lines(diff)
