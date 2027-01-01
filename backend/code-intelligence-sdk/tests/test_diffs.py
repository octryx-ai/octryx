"""Public reading of unified diffs: paths, status and numbered lines."""

import subprocess
import tempfile
import unittest
from pathlib import Path

from octryx_code_intelligence import read_diff


def section(path: str, *body: str) -> str:
    return "\n".join((f"diff --git a/{path} b/{path}", f"--- a/{path}", f"+++ b/{path}", *body)) + "\n"


def numbered(file):
    return [(line.kind, line.old, line.new, line.text) for line in file.lines]


class PathTests(unittest.TestCase):
    def test_every_changed_path_is_named(self):
        cases = {
            "spaces": (section("README.md", "@@ -1 +1 @@", "-a", "+b") + section("src/my file.py"),
                       ("README.md", "src/my file.py")),
            "separator in name": ("diff --git a/x b/x.py b/x b/x.py\nold mode 100644\nnew mode 100755\n",
                                  ("x b/x.py",)),
            "octal": ('diff --git "a/caf\\303\\251.py" "b/caf\\303\\251.py"\nindex 1..2 100644\n', ("café.py",)),
            "plain unicode": (section("src/naïve 文.py"), ("src/naïve 文.py",)),
            "escapes": ('diff --git "a/a\\tb\\"c\\\\d.py" "b/a\\tb\\"c\\\\d.py"\n', ('a\tb"c\\d.py',)),
            "crlf": (section("my file.py", "@@ -1 +1 @@", "-a", "+b").replace("\n", "\r\n"), ("my file.py",)),
            "no prefix": ("diff --git src/a b.py src/a b.py\nindex 1..2\n", ("src/a b.py",)),
            "no git header": ("--- a/my file.py\t\n+++ b/my file.py\t\n@@ -1 +1 @@\n-a\n+b\n", ("my file.py",)),
        }  # fmt: skip
        for name, (diff, paths) in cases.items():
            with self.subTest(name):
                result = read_diff(diff)
                self.assertEqual((result.paths, result.complete), (paths, True))

    def test_rename_names_both_sides(self):
        diff = (
            'diff --git a/old name.py "b/n\\303\\251w.py"\nsimilarity index 100%\n'
            'rename from old name.py\nrename to "n\\303\\251w.py"\n'
        )
        file = read_diff(diff).files[0]
        self.assertEqual((file.old_path, file.new_path, file.path), ("old name.py", "néw.py", "néw.py"))
        self.assertEqual((file.status, file.paths), ("renamed", ("old name.py", "néw.py")))

    def test_differing_header_names_without_rename_lines(self):
        for header in ("a/old name.js b/new.js", '"a/old name.js" b/new.js', 'a/old name.js "b/new.js"'):
            with self.subTest(header):
                result = read_diff(f"diff --git {header}\n")
                self.assertEqual((result.paths, result.complete), (("old name.js", "new.js"), True))
                self.assertEqual(result.files[0].status, "renamed")

    def test_added_deleted_copied_and_binary(self):
        added, deleted, copied, binary = read_diff(
            "diff --git a/n w.py b/n w.py\nnew file mode 100644\n--- /dev/null\n+++ b/n w.py\n@@ -0,0 +1 @@\n+x\n"
            "diff --git a/g ne.py b/g ne.py\ndeleted file mode 100644\n"
            "--- a/g ne.py\n+++ /dev/null\n@@ -1 +0,0 @@\n-x\n"
            "diff --git a/a.py b/b.py\nsimilarity index 100%\ncopy from a.py\ncopy to b.py\n"
            "diff --git a/i.png b/i.png\nindex 1..2 100644\nBinary files a/i.png and b/i.png differ\n"
        ).files
        self.assertEqual((added.status, added.old_path, added.path), ("added", None, "n w.py"))
        self.assertEqual((deleted.status, deleted.new_path, deleted.path), ("deleted", None, "g ne.py"))
        self.assertEqual((copied.status, copied.paths), ("copied", ("a.py", "b.py")))
        self.assertEqual((binary.status, binary.binary), ("modified", True))

    def test_unreadable_paths_are_reported(self):
        known = section("README.md", "@@ -1 +1 @@", "-a", "+b")
        for tail in ("diff --git a/one b/two b/three.py\nindex 1..2\n", "diff --git a/src\n"):
            with self.subTest(tail):
                self.assertFalse(read_diff(known + tail).complete)
        swallowed = "--- a/x.md\n+++ b/x.md\n@@ -1,9 +1,9 @@\n-a\n+b\n--- a/y.py\n+++ b/y.py\n@@ -1 +1 @@\n-a\n+b\n"
        for diff in ("no diff at all\n", "@@ -1 +1 @@\n-a\n+b\n", swallowed):
            with self.subTest(diff):
                self.assertFalse(read_diff(diff).complete)
        self.assertEqual((read_diff("").files, read_diff("").complete), ((), True))

    def test_many_files_are_all_kept(self):
        diff = "".join(f"diff --git a/{n}.py b/{n}.py\nindex 1..2\n" for n in range(6_000))
        self.assertEqual(len(read_diff(diff).paths), 6_000)


class LineTests(unittest.TestCase):
    def test_lines_carry_both_numbers_and_the_hunk_heading(self):
        diff = section("a.py", "@@ -5,3 +5,3 @@ def total():", " a", "-b", "+c", " d", "@@ -20,0 +21 @@", "+e")
        file = read_diff(diff).files[0]
        self.assertEqual([hunk.heading for hunk in file.hunks], ["def total():", ""])
        self.assertEqual(numbered(file), [
            ("context", 5, 5, "a"), ("removed", 6, None, "b"), ("added", None, 6, "c"), ("context", 7, 7, "d"),
            ("added", None, 21, "e"),
        ])  # fmt: skip
        self.assertTrue(file.complete)

    def test_only_line_feeds_end_lines(self):
        for char in "\f\v\r\x1c\x85\u2028":
            with self.subTest(repr(char)):
                diff = section("a.py", "@@ -1 +1,2 @@", "-old", f"+a{char}b", "+next")
                added = [line for line in numbered(read_diff(diff).files[0]) if line[0] == "added"]
                self.assertEqual(added, [("added", None, 1, f"a{char}b"), ("added", None, 2, "next")])

    def test_crlf_and_missing_final_newline(self):
        diff = section("a.py", "@@ -1,2 +1,2 @@", "", "-a", "\\ No newline at end of file", "+b").replace("\n", "\r\n")
        self.assertEqual(numbered(read_diff(diff).files[0]),
                         [("context", 1, 1, ""), ("removed", 2, None, "a"), ("added", None, 2, "b")])  # fmt: skip

    def test_content_that_looks_like_headers_stays_content(self):
        diff = section("a.sql", "@@ -1 +1,2 @@", "--- a/x", "+++ b/x", "+@@ -1 +1 @@")
        result = read_diff(diff)
        self.assertEqual(result.paths, ("a.sql",))
        self.assertEqual([line.text for line in result.files[0].lines], ["-- a/x", "++ b/x", "@@ -1 +1 @@"])

    def test_a_broken_hunk_keeps_the_next_file(self):
        result = read_diff(section("a.py", "@@ -1,9 +1,9 @@", "-a", "+b") + section("b c.py"))
        self.assertEqual((result.paths, result.complete), (("a.py", "b c.py"), True))
        self.assertEqual([file.complete for file in result.files], [False, True])


class GitOutputTests(unittest.TestCase):
    def test_real_git_output(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for side, text in (("old", b"one\ntwo\n"), ("new", b"one\fx\r\ntwo\nthree\n")):
                (root / side).mkdir()
                (root / side / "my café.py").write_bytes(text)
            command = ["git", "diff", "--no-index", "--no-ext-diff", "--no-color", "--src-prefix=a/", "--dst-prefix=b/"]
            done = subprocess.run([*command, "old", "new"], cwd=root, capture_output=True, check=False)
        file = read_diff(done.stdout.decode()).files[0]
        self.assertEqual((file.old_path, file.new_path), ("old/my café.py", "new/my café.py"))
        self.assertEqual([(line.new, line.text) for line in file.lines if line.kind == "added"],
                         [(1, "one\fx"), (3, "three")])  # fmt: skip


if __name__ == "__main__":
    unittest.main()
