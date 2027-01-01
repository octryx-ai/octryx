"""Explicit SQL plans order files per database and never infer membership."""

import unittest
from dataclasses import FrozenInstanceError

from octryx_code_intelligence.sql_plan import SqlDatabase, SqlPlan

ONE = SqlDatabase(baseline=("one/a.sql", "one/b.sql"), migrations=("one/1.sql", "one/2.sql", "one/3.sql"))
TWO = SqlDatabase(baseline=("two/a.sql",), migrations=("two/1.sql",))
PLAN = SqlPlan((ONE, TWO))
LISTED = (*ONE.baseline, *ONE.migrations, *TWO.baseline, *TWO.migrations)


def seen_from(source, plan=PLAN):
    return {target for target in (*LISTED, "other.sql") if plan.visible(source, target)}


class VisibilityTests(unittest.TestCase):
    def test_selected_sql_is_complete_and_in_plan_order(self):
        files = {path: "" for path in reversed(LISTED)}
        files.update({"archive/old.sql": "", "config.ini": ""})
        self.assertEqual(tuple(PLAN.select_sql(files)), LISTED)
        del files["one/a.sql"]
        with self.assertRaises(ValueError):
            PLAN.select_sql(files)

    def test_baseline_files_see_only_their_peers(self):
        for source in ONE.baseline:
            with self.subTest(source=source):
                self.assertEqual(seen_from(source), set(ONE.baseline))

    def test_a_migration_sees_the_baseline_itself_and_prior_migrations(self):
        for position, source in enumerate(ONE.migrations, 1):
            with self.subTest(source=source):
                self.assertEqual(seen_from(source), {*ONE.baseline, *ONE.migrations[:position]})

    def test_databases_are_isolated(self):
        self.assertEqual(seen_from("two/1.sql"), {"two/a.sql", "two/1.sql"})

    def test_unlisted_files_see_only_unlisted_files(self):
        self.assertEqual(seen_from("free.sql"), {"other.sql"})
        self.assertTrue(PLAN.visible("free.sql", "free.sql"))

    def test_tuple_order_decides_instead_of_the_file_name(self):
        plan = SqlPlan((SqlDatabase(migrations=("9.sql", "1.sql")),))
        self.assertTrue(plan.visible("1.sql", "9.sql"))
        self.assertFalse(plan.visible("9.sql", "1.sql"))

    def test_a_baseline_or_migrations_alone_are_enough(self):
        baseline = SqlPlan((SqlDatabase(baseline=("a.sql", "b.sql")),))
        self.assertTrue(baseline.visible("a.sql", "b.sql"))
        self.assertTrue(baseline.visible("b.sql", "a.sql"))
        self.assertTrue(SqlPlan((SqlDatabase(migrations=("a.sql",)),)).visible("a.sql", "a.sql"))


class ConstructionTests(unittest.TestCase):
    def test_values_are_immutable_and_comparable(self):
        with self.assertRaises(FrozenInstanceError):
            ONE.baseline = ()
        with self.assertRaises(FrozenInstanceError):
            PLAN.databases = ()
        self.assertEqual(PLAN, SqlPlan((ONE, TWO)))
        self.assertEqual(hash(PLAN), hash(SqlPlan((ONE, TWO))))
        self.assertNotEqual(PLAN, SqlPlan((TWO, ONE)))

    def test_empty_groups_are_rejected(self):
        with self.assertRaises(ValueError):
            SqlDatabase()
        with self.assertRaises(ValueError):
            SqlPlan(())

    def test_malformed_paths_are_rejected(self):
        paths = (
            "", ".", "..", "/a.sql", "./a.sql", "../a.sql", "a/../b.sql", "a//b.sql", "a\\b.sql", "C:/a.sql",
            "a.sql/", "a.sql\n", "a\0.sql", "a", "a.txt", "a.sql.bak", "a" * 1_024 + ".sql", None, 1, b"a.sql",
        )  # fmt: skip
        for path in paths:
            for field in ("baseline", "migrations"):
                with self.subTest(path=path, field=field), self.assertRaises(ValueError):
                    SqlDatabase(**{field: (path,)})

    def test_containers_must_be_tuples(self):
        for paths in (["a.sql"], "a.sql", {"a.sql"}, None):
            for field in ("baseline", "migrations"):
                with self.subTest(paths=paths, field=field), self.assertRaises(ValueError):
                    SqlDatabase(**{field: paths})
        for databases in ([ONE], ONE, None, ("a.sql",), (ONE, None)):
            with self.subTest(databases=databases), self.assertRaises(ValueError):
                SqlPlan(databases)

    def test_duplicates_are_rejected_anywhere(self):
        groups = (
            {"baseline": ("a.sql", "a.sql")},
            {"migrations": ("a.sql", "a.sql")},
            {"baseline": ("a.sql",), "migrations": ("a.sql",)},
        )
        for group in groups:
            with self.subTest(group=group), self.assertRaises(ValueError):
                SqlDatabase(**group)
        for other in (SqlDatabase(baseline=("one/1.sql",)), SqlDatabase(migrations=("one/a.sql",)), ONE):
            with self.subTest(other=other), self.assertRaises(ValueError):
                SqlPlan((ONE, other))

    def test_the_sql_suffix_ignores_case_like_the_scanner(self):
        self.assertEqual(SqlDatabase(baseline=("A.SQL",)).baseline, ("A.SQL",))


class ValidateTests(unittest.TestCase):
    def test_complete_files_are_accepted(self):
        self.assertIsNone(PLAN.validate({**dict.fromkeys(LISTED, ""), "other.sql": ""}))

    def test_every_listed_path_must_be_present_as_text(self):
        for path in LISTED:
            files = dict.fromkeys(LISTED, "")
            del files[path]
            with self.subTest(path=path, content="missing"), self.assertRaises(ValueError):
                PLAN.validate(files)
            for content in (None, b"", 1):
                with self.subTest(path=path, content=content), self.assertRaises(ValueError):
                    PLAN.validate({**files, path: content})


class PointerTests(unittest.TestCase):
    def load(self, content, pointer="db/current.txt", following=()):
        files = {pointer: content, "db/7.sql": "", "7.sql": "", "db/sub/7.sql": ""}
        return SqlDatabase.from_pointer(baseline=("base.sql",), pointer=pointer, files=files, following=following)

    def test_the_named_sibling_is_the_first_migration(self):
        for content in ("7.sql", "7.sql\n", "\ufeff7.sql\r\n", "  7.sql  "):
            with self.subTest(content=content):
                self.assertEqual(self.load(content), SqlDatabase(("base.sql",), ("db/7.sql",)))

    def test_a_pointer_in_the_repository_root(self):
        self.assertEqual(self.load("7.sql", pointer="current").migrations, ("7.sql",))

    def test_following_paths_keep_their_order(self):
        database = self.load("7.sql", following=("next/9.sql", "next/8.sql"))
        self.assertEqual(database.migrations, ("db/7.sql", "next/9.sql", "next/8.sql"))

    def test_unsafe_or_ambiguous_content_is_rejected(self):
        contents = (
            "", "\n", ".", "..", "sub/7.sql", "../7.sql", "./7.sql", "/7.sql", "sub\\7.sql", "C:7.sql", "*.sql",
            "${NAME}.sql", "7.sql\n8.sql", "7.sql 8.sql", "# 7.sql", "7", "7.txt", "missing.sql", None, b"7.sql",
        )  # fmt: skip
        for content in contents:
            with self.subTest(content=content), self.assertRaises(ValueError):
                self.load(content)

    def test_extension_does_not_select_the_pointer_format(self):
        self.assertEqual(self.load("7.sql", pointer="db/current.sql").migrations, ("db/7.sql",))
        with self.assertRaises(ValueError):
            self.load("current.sql", pointer="db/current.sql")

    def test_malformed_pointers_are_rejected(self):
        for pointer in ("", "/db/current", "./current", "db/../current", "db/current/", None, 1):
            with self.subTest(pointer=pointer), self.assertRaises(ValueError):
                self.load("7.sql", pointer=pointer)

    def test_a_missing_pointer_is_rejected(self):
        with self.assertRaises(ValueError):
            SqlDatabase.from_pointer(baseline=(), pointer="db/current", files={"db/7.sql": ""})

    def test_a_migration_that_is_not_text_is_rejected(self):
        files = {"db/current": "7.sql", "db/7.sql": None}
        with self.assertRaises(ValueError):
            SqlDatabase.from_pointer(baseline=(), pointer="db/current", files=files)

    def test_following_paths_are_validated(self):
        for following in (("db/7.sql",), ("base.sql",), ("a.txt",), ("../a.sql",), ["a.sql"], "a.sql", None):
            with self.subTest(following=following), self.assertRaises(ValueError):
                self.load("7.sql", following=following)


if __name__ == "__main__":
    unittest.main()
