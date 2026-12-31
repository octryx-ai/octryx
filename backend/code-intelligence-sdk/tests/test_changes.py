import json
import unittest
from unittest.mock import patch

from octryx_code_intelligence import changes
from octryx_code_intelligence.changes import resolve_changes


def node(node_id, start=None, end=None, *, path="src/app.py", node_type="function"):
    return {"id": node_id, "path": path, "node_type": node_type, "line_start": start, "line_end": end}


def file_node(node_id="file", path="src/app.py"):
    return node(node_id, path=path, node_type="file")


def git_diff(*body, path="src/app.py"):
    return "\n".join((f"diff --git a/{path} b/{path}", f"--- a/{path}", f"+++ b/{path}", *body)) + "\n"


# Lines 1-4 are module scope, the class spans 5-20 with methods at 6-10 and 12-20.
GRAPH = [
    file_node(),
    node("class", 5, 20, node_type="class"),
    node("first", 6, 10, node_type="method"),
    node("second", 12, 20, node_type="method"),
    node("tail", 30, 40),
    node("other", 1, 100, path="src/other.py"),
]


class LineRangeTests(unittest.TestCase):
    def test_overfull_hunk_is_incomplete(self):
        result = resolve_changes(git_diff("@@ -7 +7 @@", "-old", "+new", "-extra", "+extra"), GRAPH)
        self.assertTrue(result["truncated"])


    def test_result_is_json_and_complete(self):
        result = resolve_changes(git_diff("@@ -7 +7 @@", "-old", "+new"), GRAPH)
        self.assertEqual(
            json.loads(json.dumps(result)),
            {
                "node_ids": ["first"],
                "unmatched_paths": [],
                "changed_paths": ["src/app.py"],
                "warnings": [],
                "truncated": False,
            },
        )

    def test_side_selects_old_or_new_line_numbers(self):
        diff = git_diff("@@ -7 +35 @@", "-old", "+new")
        self.assertEqual(resolve_changes(diff, GRAPH)["node_ids"], ["first"])
        self.assertEqual(resolve_changes(diff, GRAPH, side="head")["node_ids"], ["tail"])

    def test_context_lines_are_not_changes(self):
        diff = git_diff("@@ -9,5 +9,5 @@", " a", " b", " c", "-old", "+new", " d")
        self.assertEqual(resolve_changes(diff, GRAPH)["node_ids"], ["second"])

    def test_change_between_members_seeds_the_class(self):
        result = resolve_changes(git_diff("@@ -11 +11 @@", "-old", "+new"), GRAPH)
        self.assertEqual(result["node_ids"], ["class"])

    def test_change_across_symbols_seeds_each_innermost_one(self):
        diff = git_diff("@@ -10,3 +9,0 @@", "-a", "-b", "-c")
        self.assertEqual(resolve_changes(diff, GRAPH)["node_ids"], ["class", "first", "second"])

    def test_module_scope_change_seeds_the_file(self):
        result = resolve_changes(git_diff("@@ -2 +2 @@", "-old", "+new"), GRAPH)
        self.assertEqual(result["node_ids"], ["file"])
        self.assertEqual(result["warnings"], [])

    def test_adjacent_symbols_leave_no_module_scope_between_them(self):
        nodes = [file_node(), node("a", 1, 2), node("b", 3, 4)]
        diff = git_diff("@@ -2,2 +1,0 @@", "-x", "-y")
        self.assertEqual(resolve_changes(diff, nodes)["node_ids"], ["a", "b"])

    def test_module_scope_change_without_file_node_is_reported(self):
        result = resolve_changes(git_diff("@@ -2 +2 @@", "-old", "+new"), [node("tail", 30, 40)])
        self.assertEqual(result["node_ids"], [])
        self.assertEqual(result["unmatched_paths"], ["src/app.py"])
        self.assertIn("no file node", result["warnings"][0])


class InsertionTests(unittest.TestCase):
    def test_insertion_inside_a_symbol(self):
        for body in (("@@ -7,0 +8 @@", "+new"), ("@@ -7,2 +7,3 @@", " a", "+new", " b")):
            result = resolve_changes(git_diff(*body), GRAPH)
            self.assertEqual(result["node_ids"], ["first"])
            self.assertEqual(result["warnings"], [])

    def test_insertion_before_a_symbol_is_module_scope(self):
        result = resolve_changes(git_diff("@@ -29,0 +30 @@", "+new"), GRAPH)
        self.assertEqual(result["node_ids"], ["file"])

    def test_insertion_at_file_start(self):
        result = resolve_changes(git_diff("@@ -0,0 +1 @@", "+new"), [file_node(), node("a", 1, 5)])
        self.assertEqual(result["node_ids"], ["file"])

    def test_insertion_after_a_symbol_is_ambiguous(self):
        result = resolve_changes(git_diff("@@ -40,0 +41 @@", "+new"), GRAPH)
        self.assertEqual(result["node_ids"], ["file", "tail"])
        self.assertIn("directly after line 40", result["warnings"][0])

    def test_pure_deletion_is_a_gap_on_head(self):
        result = resolve_changes(git_diff("@@ -8,2 +7,0 @@", "-a", "-b"), GRAPH, side="head")
        self.assertEqual(result["node_ids"], ["first"])


class FileStateTests(unittest.TestCase):
    ADDED = (
        "diff --git a/src/app.py b/src/app.py\nnew file mode 100644\n"
        "--- /dev/null\n+++ b/src/app.py\n@@ -0,0 +1 @@\n+x\n"
    )
    DELETED = (
        "diff --git a/src/app.py b/src/app.py\ndeleted file mode 100644\n"
        "--- a/src/app.py\n+++ /dev/null\n@@ -1 +0,0 @@\n-x\n"
    )
    ALL = ["file", "class", "first", "second", "tail"]

    def test_added_file(self):
        base = resolve_changes(self.ADDED, GRAPH)
        self.assertEqual((base["node_ids"], base["unmatched_paths"]), ([], ["src/app.py"]))
        self.assertIn("does not exist on the base side", base["warnings"][0])
        self.assertEqual(resolve_changes(self.ADDED, GRAPH, side="head")["node_ids"], self.ALL)

    def test_deleted_file(self):
        self.assertEqual(resolve_changes(self.DELETED, GRAPH)["node_ids"], self.ALL)
        head = resolve_changes(self.DELETED, GRAPH, side="head")
        self.assertEqual((head["node_ids"], head["changed_paths"]), ([], ["src/app.py"]))
        self.assertIn("does not exist on the head side", head["warnings"][0])

    def test_plain_diff_uses_dev_null(self):
        diff = "--- /dev/null\n+++ b/src/app.py\n@@ -0,0 +1 @@\n+x\n"
        self.assertEqual(resolve_changes(diff, GRAPH, side="head")["node_ids"], self.ALL)

    def test_rename_uses_the_path_of_each_side(self):
        diff = "diff --git a/old name.py b/new.py\nsimilarity index 90%\nrename from old name.py\nrename to new.py\n"
        hunk = "--- a/old name.py\t\n+++ b/new.py\n@@ -2 +2 @@\n-a\n+b\n"
        nodes = [
            file_node("old-file", "old name.py"),
            node("old", 1, 5, path="old name.py"),
            file_node("new-file", "new.py"),
            node("new", 1, 5, path="new.py"),
        ]
        self.assertEqual(resolve_changes(diff, nodes)["node_ids"], ["old-file"])
        self.assertEqual(resolve_changes(diff + hunk, nodes)["node_ids"], ["old-file", "old"])
        head = resolve_changes(diff + hunk, nodes, side="head")
        self.assertEqual((head["node_ids"], head["changed_paths"]), (["new-file", "new"], ["new.py"]))

    def test_copy_is_an_addition_of_the_target(self):
        diff = (
            "diff --git a/src/base.py b/src/app.py\nsimilarity index 100%\ncopy from src/base.py\ncopy to src/app.py\n"
        )
        self.assertEqual(resolve_changes(diff, GRAPH)["unmatched_paths"], ["src/app.py"])
        self.assertEqual(resolve_changes(diff, GRAPH, side="head")["node_ids"], self.ALL)

    def test_binary_change_uses_the_file_node(self):
        header = "diff --git a/src/app.py b/src/app.py\nindex 1..2 100644\n"
        for marker in ("Binary files a/src/app.py and b/src/app.py differ\n", "GIT binary patch\nliteral 1\nabc\n"):
            result = resolve_changes(header + marker, GRAPH)
            self.assertEqual(result["node_ids"], ["file"])
            self.assertIn("binary", result["warnings"][0])

    def test_mode_change_uses_the_file_node(self):
        diff = "diff --git a/src/app.py b/src/app.py\nold mode 100644\nnew mode 100755\n"
        self.assertEqual(resolve_changes(diff, GRAPH)["node_ids"], ["file"])

    def test_combined_diff_is_reported(self):
        diff = "diff --cc src/app.py\n--- a/src/app.py\n+++ b/src/app.py\n@@@ -1,1 -1,1 +1,1 @@@\n- a\n -b\n++c\n"
        result = resolve_changes(diff, GRAPH)
        self.assertEqual(result["node_ids"], ["file"])
        self.assertIn("combined", result["warnings"][0])


class AmbiguityTests(unittest.TestCase):
    CHANGE = git_diff("@@ -3 +3 @@", "-a", "+b")

    def test_identical_spans_are_all_used(self):
        result = resolve_changes(self.CHANGE, [node("b", 1, 5), node("a", 1, 5)])
        self.assertEqual(result["node_ids"], ["a", "b"])
        self.assertIn("several nodes", result["warnings"][0])

    def test_partially_overlapping_spans_are_all_used(self):
        result = resolve_changes(self.CHANGE, [node("a", 1, 4), node("b", 3, 8)])
        self.assertEqual(result["node_ids"], ["a", "b"])
        self.assertIn("partially overlapping", result["warnings"][0])

    def test_route_does_not_hide_its_handler(self):
        nodes = [node("handler", 1, 9), node("route", 3, 3, node_type="route")]
        self.assertEqual(resolve_changes(self.CHANGE, nodes)["node_ids"], ["handler", "route"])

    def test_nodes_without_usable_lines_are_reported(self):
        result = resolve_changes(self.CHANGE, [node("exact", 3), node("nowhere")])
        self.assertEqual(result["node_ids"], ["exact"])
        self.assertEqual(len(result["warnings"]), 2)

    def test_repeated_path_is_reported(self):
        result = resolve_changes(self.CHANGE + git_diff("@@ -35 +35 @@", "-a", "+b"), GRAPH)
        self.assertEqual(result["node_ids"], ["file", "tail"])
        self.assertIn("more than once", result["warnings"][0])


class ParserTests(unittest.TestCase):
    def test_empty_diff(self):
        expected = {"node_ids": [], "unmatched_paths": [], "changed_paths": [], "warnings": [], "truncated": False}
        self.assertEqual(resolve_changes("", GRAPH), expected)

    def test_unrecognized_text_and_invalid_side(self):
        self.assertEqual(len(resolve_changes("not a diff\n", GRAPH)["warnings"]), 1)
        with self.assertRaises(ValueError):
            resolve_changes("", GRAPH, side="old")

    def test_body_text_resembling_headers(self):
        diff = git_diff("@@ -7,2 +7,2 @@", "--- a/src/other.py", "-x", "+++ b/src/other.py", "+y")
        self.assertEqual(resolve_changes(diff, GRAPH)["changed_paths"], ["src/app.py"])

    def test_missing_final_newline_marker_does_not_split_a_replacement(self):
        diff = git_diff("@@ -40 +40 @@", "-a", "\\ No newline at end of file", "+b", "\\ No newline at end of file")
        result = resolve_changes(diff, GRAPH)
        self.assertEqual((result["node_ids"], result["warnings"]), (["tail"], []))

    def test_crlf_and_form_feed_content(self):
        diff = git_diff("@@ -7,2 +7,2 @@", " a\fb", "-old", "+new").replace("\n", "\r\n")
        result = resolve_changes(diff, GRAPH)
        self.assertEqual((result["node_ids"], result["warnings"]), (["first"], []))

    def test_quoted_and_unprefixed_paths(self):
        quoted = 'diff --git "a/caf\\303\\251.py" "b/caf\\303\\251.py"\nold mode 100644\nnew mode 100755\n'
        self.assertEqual(resolve_changes(quoted, [])["changed_paths"], ["caf\u00e9.py"])
        plain = "--- a/x.py\n+++ a/x.py\n@@ -1 +1 @@\n-a\n+b\n"
        self.assertEqual(resolve_changes(plain, [])["changed_paths"], ["a/x.py"])

    def test_cut_off_hunk_is_incomplete(self):
        result = resolve_changes(git_diff("@@ -7,3 +7,3 @@", "-old", "+new"), GRAPH)
        self.assertEqual(result["node_ids"], ["file", "first"])
        self.assertTrue(result["truncated"])
        self.assertIn("cut-off", result["warnings"][0])


class BoundTests(unittest.TestCase):
    DIFF = git_diff("@@ -7 +7 @@", "-a", "+b") + git_diff("@@ -7 +7 @@", "-a", "+b", path="src/other.py")

    def test_limits_mark_the_result_truncated(self):
        first_file = len(git_diff("@@ -7 +7 @@", "-a", "+b"))
        for name, limit in (
            ("MAX_FILES", 1),
            ("MAX_NODES", len(GRAPH) - 1),
            ("MAX_SEED_NODES", 1),
            ("MAX_DIFF_CHARS", first_file + 5),
        ):
            with self.subTest(name), patch.object(changes, name, limit):
                result = resolve_changes(self.DIFF, GRAPH)
                self.assertEqual(result["node_ids"], ["first"])
                self.assertTrue(result["truncated"])
                self.assertTrue(result["warnings"])

    def test_warnings_are_bounded(self):
        diff = "".join(f"diff --git a/{name} b/{name}\nindex 1..2\n" for name in "xyz")
        with patch.object(changes, "MAX_WARNINGS", 2):
            result = resolve_changes(diff, [])
        self.assertEqual(len(result["warnings"]), 3)
        self.assertEqual(result["warnings"][-1], "Further warnings omitted.")
        self.assertTrue(result["truncated"])


if __name__ == "__main__":
    unittest.main()
