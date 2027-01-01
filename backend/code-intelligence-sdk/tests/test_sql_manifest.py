"""The versioned SQL plan document is strict, bounded and never echoed in errors."""

import json
import unittest

from octryx_code_intelligence.sql_manifest import (
    MAX_DATABASES,
    MAX_PLAN_CHARS,
    MAX_PLAN_PATHS,
    SQL_PLAN_PATH,
    load_sql_plan,
)
from octryx_code_intelligence.sql_plan import SqlDatabase, SqlPlan

FILES = {
    "base.sql": "", "patch.sql": "", "later.sql": "", "db/7.sql": "",
    "current.sql": "first.sql\n", "first.sql": "", "db/current": "7.sql",
}  # fmt: skip


def document(*databases, **fields):
    return json.dumps({"version": 1, "databases": list(databases), **fields})


class LoadTests(unittest.TestCase):
    def test_the_plan_lives_in_the_repository_root(self):
        self.assertEqual(SQL_PLAN_PATH, "octryx-sql-plan.json")

    def test_lists_and_pointers_form_one_plan(self):
        text = document(
            {"baseline": ["base.sql"], "migrations": ["patch.sql"]},
            {"pointer": "current.sql", "following": ["later.sql"]},
        )
        expected = SqlPlan((SqlDatabase(("base.sql",), ("patch.sql",)), SqlDatabase((), ("first.sql", "later.sql"))))
        self.assertEqual(load_sql_plan(text, FILES), expected)

    def test_optional_fields_may_be_absent(self):
        cases = (
            ({"baseline": ["base.sql"]}, SqlDatabase(("base.sql",))),
            ({"migrations": ["patch.sql", "base.sql"]}, SqlDatabase((), ("patch.sql", "base.sql"))),
            ({"pointer": "db/current"}, SqlDatabase((), ("db/7.sql",))),
            ({"baseline": ["base.sql"], "pointer": "db/current"}, SqlDatabase(("base.sql",), ("db/7.sql",))),
        )
        for group, database in cases:
            with self.subTest(group=group):
                self.assertEqual(load_sql_plan(document(group), FILES), SqlPlan((database,)))


class RejectionTests(unittest.TestCase):
    def assert_rejected(self, text, files=FILES, message=""):
        with self.assertRaisesRegex(ValueError, message) as caught:
            load_sql_plan(text, files)
        self.assertIs(type(caught.exception), ValueError)
        return caught.exception

    def test_unreadable_documents(self):
        texts = ("", "{", "[]", "null", "1", document({"baseline": ["base.sql"]}) + "x", "[" * 200_000, None, b"{}", {})
        for text in texts:
            with self.subTest(text=str(text)[:20]):
                self.assert_rejected(text)

    def test_duplicate_keys_at_any_level(self):
        texts = (
            '{"version":1,"version":1,"databases":[{"baseline":["base.sql"]}]}',
            '{"version":1,"databases":[{"baseline":["base.sql"],"baseline":["base.sql"]}]}',
        )
        for text in texts:
            with self.subTest(text=text):
                self.assert_rejected(text, message="duplicate keys")

    def test_only_the_integer_version_one(self):
        for version in (True, False, 1.0, "1", None, 0, 2, [1]):
            with self.subTest(version=version):
                self.assert_rejected(document({"baseline": ["base.sql"]}, version=version), message="version")

    def test_unknown_or_missing_document_fields(self):
        self.assert_rejected(document({"baseline": ["base.sql"]}, extra=1))
        self.assert_rejected('{"version":1}')
        self.assert_rejected('{"databases":[{"baseline":["base.sql"]}]}')

    def test_databases_must_be_a_filled_list_of_groups(self):
        for databases in ([], {}, None, "base.sql", ["base.sql"], [None], [[]], [{}]):
            with self.subTest(databases=databases):
                self.assert_rejected(document(databases=databases))

    def test_malformed_groups(self):
        groups = (
            {"baseline": []},
            {"baseline": ["base.sql"], "extra": []},
            {"migrations": ["patch.sql"], "pointer": "current.sql"},
            {"migrations": ["patch.sql"], "following": ["later.sql"]},
            {"baseline": ["base.sql"], "following": ["later.sql"]},
            {"baseline": "base.sql"},
            {"baseline": None, "migrations": ["patch.sql"]},
            {"migrations": [["patch.sql"]]},
            {"migrations": [1]},
            {"migrations": ["../patch.sql"]},
            {"migrations": ["patch.sql", "patch.sql"]},
            {"pointer": None},
            {"pointer": ["current.sql"]},
            {"pointer": "/current.sql"},
            {"pointer": "current.sql", "following": "later.sql"},
            {"pointer": "current.sql", "following": ["first.sql"]},
        )
        for group in groups:
            with self.subTest(group=group):
                self.assert_rejected(document(group))

    def test_a_file_belongs_to_one_database(self):
        self.assert_rejected(document({"baseline": ["base.sql"]}, {"migrations": ["base.sql"]}))

    def test_listed_files_must_be_present_as_text(self):
        text = document({"baseline": ["base.sql"], "pointer": "current.sql", "following": ["later.sql"]})
        for path in ("base.sql", "current.sql", "first.sql", "later.sql"):
            for content in (None, b"first.sql"):
                with self.subTest(path=path, content=content):
                    self.assert_rejected(text, {**FILES, path: content})
            with self.subTest(path=path, content="missing"):
                self.assert_rejected(text, {key: value for key, value in FILES.items() if key != path})

    def test_errors_do_not_contain_or_chain_supplied_data(self):
        texts = (
            '{"marker":',
            '{"marker":1,"marker":1}',
            document({"baseline": ["base.sql"]}, marker=1),
            document({"baseline": ["base.sql"]}, version="marker"),
            document({"marker": []}),
            document({"baseline": ["marker.sql"]}),
            document({"pointer": "marker"}),
            document({"pointer": "db/marker"}),
        )
        for text in texts:
            with self.subTest(text=text):
                error = self.assert_rejected(text, {**FILES, "db/marker": "marker.sql"})
                self.assertNotIn("marker", str(error))
                self.assertIsNone(error.__cause__)
                self.assertIsNone(error.__context__)


class LimitTests(unittest.TestCase):
    def assert_limit(self, accepted, rejected, files):
        self.assertIsInstance(load_sql_plan(accepted, files), SqlPlan)
        with self.assertRaisesRegex(ValueError, "too (large|many)"):
            load_sql_plan(rejected, files)

    def test_document_size(self):
        text = document({"baseline": ["base.sql"]})
        self.assert_limit(text.ljust(MAX_PLAN_CHARS), text.ljust(MAX_PLAN_CHARS + 1), FILES)

    def test_database_count(self):
        groups = [{"baseline": [f"{number}.sql"]} for number in range(MAX_DATABASES + 1)]
        files = {path: "" for group in groups for path in group["baseline"]}
        self.assert_limit(document(*groups[:-1]), document(*groups), files)

    def test_path_count_spans_all_databases_and_includes_the_pointer(self):
        paths = [f"{number}.sql" for number in range(MAX_PLAN_PATHS)]
        files = {**FILES, **dict.fromkeys(paths, "")}
        pointer = {"pointer": "current.sql"}
        self.assert_limit(document({"baseline": paths[1:]}, pointer), document({"baseline": paths}, pointer), files)


if __name__ == "__main__":
    unittest.main()
