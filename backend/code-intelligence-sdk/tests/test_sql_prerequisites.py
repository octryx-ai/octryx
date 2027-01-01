"""Prerequisite headers are opt-in, explicit and never repaired: any doubt rejects the plan."""

import json
import unittest
from unittest import mock

from octryx_code_intelligence import sql_manifest, sql_prerequisites
from octryx_code_intelligence.sql_manifest import load_sql_plan
from octryx_code_intelligence.sql_plan import SqlDatabase, SqlPlan


def requires(*names, header="require"):
    return "".join(f"-- {header}: {name}\n" for name in names) + "SELECT 1;\n"


def load(files, *groups):
    return load_sql_plan(json.dumps({"version": 1, "databases": list(groups)}), files)


def listed(*migrations, header="require", **fields):
    return {"migrations": list(migrations), "prerequisite_header": header, **fields}


def order(files, *migrations, **fields):
    return load(files, listed(*migrations, **fields)).databases[0].migrations


class ExpansionTests(unittest.TestCase):
    def test_headers_are_plain_comments_without_the_option(self):
        files = {"a.sql": requires("missing.sql", "../bad")}
        self.assertEqual(load(files, {"migrations": ["a.sql"]}), SqlPlan((SqlDatabase((), ("a.sql",)),)))

    def test_prerequisites_run_recursively_before_their_migration(self):
        files = {"a.sql": requires("b.sql", "d.sql"), "b.sql": requires("c.sql"), "c.sql": "", "d.sql": ""}
        self.assertEqual(order(files, "a.sql"), ("c.sql", "b.sql", "d.sql", "a.sql"))

    def test_shared_prerequisites_are_listed_once_and_the_declared_order_is_kept(self):
        files = {
            "z.sql": requires("base.sql"),
            "a.sql": requires("mid.sql", "base.sql", "z.sql"),
            "mid.sql": requires("base.sql"),
            "base.sql": "",
        }
        self.assertEqual(order(files, "z.sql", "a.sql"), ("base.sql", "z.sql", "mid.sql", "a.sql"))

    def test_pointer_groups_are_expanded_with_all_following_files(self):
        files = {
            "db/current": "b.sql", "db/b.sql": requires("a.sql"), "db/a.sql": "",
            "db/d.sql": requires("a.sql", "c.sql"), "db/c.sql": "", "base.sql": "",
        }  # fmt: skip
        group = {
            "baseline": ["base.sql"], "pointer": "db/current", "following": ["db/d.sql"],
            "default_schema": "app", "prerequisite_header": "require",
        }  # fmt: skip
        expected = SqlDatabase(("base.sql",), ("db/a.sql", "db/b.sql", "db/c.sql", "db/d.sql"), "app")
        self.assertEqual(load(files, group), SqlPlan((expected,)))

    def test_the_baseline_is_kept_and_satisfies_prerequisites(self):
        files = {"y.sql": requires("missing.sql"), "x.sql": "", "a.sql": requires("y.sql")}
        database = load(files, listed("a.sql", baseline=["y.sql", "x.sql"])).databases[0]
        self.assertEqual(database, SqlDatabase(("y.sql", "x.sql"), ("a.sql",)))

    def test_names_are_siblings_of_the_requiring_file(self):
        files = {"db/a.sql": requires("b.sql"), "db/b.sql": "", "b.sql": ""}
        self.assertEqual(order(files, "db/a.sql"), ("db/b.sql", "db/a.sql"))

    def test_each_group_uses_its_own_header(self):
        files = {"a.sql": requires("b.sql", header="needs"), "b.sql": "", "c.sql": requires("no.sql"), "d.sql": ""}
        plan = load(files, listed("a.sql", header="needs"), {"migrations": ["c.sql"]})
        self.assertEqual([item.migrations for item in plan.databases], [("b.sql", "a.sql"), ("c.sql",)])

    def test_long_chains_do_not_recurse(self):
        count = 5_000
        files = {f"{number}.sql": requires(f"{number + 1}.sql") for number in range(count)} | {f"{count}.sql": ""}
        self.assertEqual(order(files, "0.sql"), tuple(f"{number}.sql" for number in range(count, -1, -1)))


class HeaderTests(unittest.TestCase):
    def test_leading_comments_and_blank_lines_may_surround_directives(self):
        for newline in ("\n", "\r\n", "\r"):
            lines = ("\ufeff-- Title", "", "  --", " --  require:\tb.sql ", "-- note: x", "-- require: c.sql")
            text = newline.join(lines)
            with self.subTest(newline=newline):
                self.assertEqual(order({"a.sql": text, "b.sql": "", "c.sql": ""}, "a.sql"), ("b.sql", "c.sql", "a.sql"))

    def test_directives_after_license_are_read_but_nested_comments_are_opaque(self):
        text = "/* license /* nested */\n-- require: hidden.sql\n*/\n-- require: b.sql"
        self.assertEqual(order({"a.sql": text, "b.sql": ""}, "a.sql"), ("b.sql", "a.sql"))
        with self.assertRaises(ValueError):
            order({"a.sql": "/* unclosed\n-- require: b.sql"}, "a.sql")

    def test_other_forms_are_ignored(self):
        texts = (
            "-- require b.sql", "-- Require: b.sql", "-- requires: b.sql", "-- we require: b.sql", "-- @require: b.sql",
            "--- require: b.sql", "# require: b.sql", "/* require: b.sql */", "/*\n-- require: b.sql\n*/",
            "SELECT 1; -- require: b.sql", "SELECT 1;\n-- require: b.sql", "-- note\u2028-- require: b.sql", "",
        )  # fmt: skip
        for text in texts:
            with self.subTest(text=text):
                self.assertEqual(order({"a.sql": text}, "a.sql"), ("a.sql",))


class RejectionTests(unittest.TestCase):
    def assert_rejected(self, files, *groups, message=""):
        with self.assertRaisesRegex(ValueError, message) as caught:
            load(files, *groups)
        self.assertIs(type(caught.exception), ValueError)
        self.assertNotIn("marker", str(caught.exception))
        self.assertIsNone(caught.exception.__cause__)
        self.assertIsNone(caught.exception.__context__)

    def test_the_header_must_be_a_simple_ascii_identifier(self):
        values = ("", " ", "a b", "a-b", "a:b", "2a", ".*", "a\n", "requ\u00efre", "a" * 64, None, 1, True, ["require"])
        for value in values:
            for group in (listed("a.sql", header=value), {"baseline": ["a.sql"], "prerequisite_header": value}):
                with self.subTest(group=group):
                    self.assert_rejected({"a.sql": ""}, group)

    def test_the_header_does_not_replace_the_files(self):
        self.assert_rejected({}, {"prerequisite_header": "require"})

    def test_malformed_directives(self):
        comments = (
            "-- require:", "-- require: ", "--require: marker.sql", "-- require : marker.sql",
            "-- require: marker", "-- require: marker.txt", "-- require: .sql", "-- require: ../marker.sql",
            "-- require: ./marker.sql", "-- require: db/marker.sql", "-- require: db\\marker.sql",
            "-- require: /marker.sql", "-- require: 'marker.sql'", "-- require: marker.sql;",
            "-- require: marker.sql, b.sql", "-- require: marker.sql b.sql", "-- require: marker.sql -- why",
            "-- require: C:marker.sql", "-- require: *.sql", "-- require: marker.sql\0", "-- require: marker.sql\u00a0",
        )  # fmt: skip
        for comment in comments:
            with self.subTest(comment=comment):
                files = {"db/a.sql": comment, "marker.sql": "", "db/marker.sql": "", "db/b.sql": ""}
                self.assert_rejected(files, listed("db/a.sql"), message="malformed")

    def test_missing_or_non_text_prerequisites(self):
        for extra in ({}, {"marker.sql": None}, {"marker.sql": b""}, {"Marker.sql": ""}, {"db/marker.sql": ""}):
            with self.subTest(extra=extra):
                self.assert_rejected({"a.sql": requires("marker.sql"), **extra}, listed("a.sql"), message="missing")

    def test_a_file_may_not_repeat_a_prerequisite(self):
        files = {"a.sql": requires("marker.sql", "marker.sql"), "marker.sql": ""}
        self.assert_rejected(files, listed("a.sql"), message="duplicate")

    def test_cycles(self):
        cases = (
            {"a.sql": requires("a.sql")},
            {"a.sql": requires("marker.sql"), "marker.sql": requires("a.sql")},
            {"a.sql": requires("b.sql"), "b.sql": requires("marker.sql"), "marker.sql": requires("b.sql")},
        )
        for files in cases:
            with self.subTest(files=files):
                self.assert_rejected(files, listed("a.sql"), message="cycle")

    def test_prerequisites_may_not_contradict_the_declared_order(self):
        cases = (
            {"a.sql": requires("marker.sql"), "marker.sql": ""},
            {"a.sql": requires("b.sql"), "b.sql": requires("marker.sql"), "marker.sql": ""},
        )
        for files in cases:
            with self.subTest(files=files):
                self.assert_rejected(files, listed("a.sql", "marker.sql"), message="declared order")

    def test_groups_may_not_share_expanded_files(self):
        files = {"a.sql": requires("marker.sql"), "b.sql": requires("marker.sql"), "marker.sql": ""}
        others = ({"baseline": ["marker.sql"]}, {"migrations": ["marker.sql"]}, listed("b.sql"))
        for other in others:
            for groups in ((listed("a.sql"), other), (other, listed("a.sql"))):
                with self.subTest(groups=groups):
                    self.assert_rejected(files, *groups, message="more than one database")

    def test_the_path_limit_covers_all_expanded_groups(self):
        files = {"a.sql": requires("b.sql"), "b.sql": "", "c.sql": requires("d.sql"), "d.sql": "", "e.sql": ""}
        groups = (listed("a.sql"), listed("c.sql"), {"baseline": ["e.sql"]})
        with mock.patch.object(sql_manifest, "MAX_PLAN_PATHS", 5):
            self.assertIsInstance(load(files, *groups), SqlPlan)
        with mock.patch.object(sql_manifest, "MAX_PLAN_PATHS", 4):
            self.assert_rejected(files, *groups, message="too many paths")

    def test_the_number_of_directives_per_file_is_limited(self):
        files = {"a.sql": requires("b.sql", "c.sql"), "b.sql": "", "c.sql": ""}
        with mock.patch.object(sql_prerequisites, "MAX_FILE_PREREQUISITES", 2):
            self.assertEqual(order(files, "a.sql"), ("b.sql", "c.sql", "a.sql"))
        with mock.patch.object(sql_prerequisites, "MAX_FILE_PREREQUISITES", 1):
            self.assert_rejected(files, listed("a.sql"), message="too many prerequisites")


if __name__ == "__main__":
    unittest.main()
