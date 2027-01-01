"""The gap report explains exactly the SQL sites that the graph diagnostics count."""

import unittest
from unittest.mock import patch

from octryx_code_intelligence import SqlDatabase, SqlPlan, entities
from octryx_code_intelligence.entities import entity_report
from octryx_code_intelligence.sql_gaps import SqlGapsIncompleteError, sql_reference_gaps

PREFIX = "unresolved SQL reference: "


def planned(*texts):
    files = {f"{number}.sql": text for number, text in enumerate(texts)}
    return files, SqlPlan((SqlDatabase(("0.sql",), tuple(files)[1:], default_schema="app"),))


class GapTestCase(unittest.TestCase):
    def check(self, files, plan):
        """Return the report after comparing its sites with the diagnostics and the graph warnings."""
        report = sql_reference_gaps(files, sql_plan=plan)
        graph, diagnostics = entity_report(plan.select_sql(files), sql_plan=plan)
        self.assertFalse(diagnostics.incomplete)
        self.assertEqual(report.unresolved, diagnostics.unresolved)
        warned = {text for text in graph["warnings"] if text.startswith(PREFIX)}
        self.assertEqual({f"{PREFIX}{path}:{line}" for path, line in report.sites}, warned)
        self.assertEqual({(gap.path, gap.line) for gap in report.gaps}, set(report.sites))
        return report

    def rows(self, *texts):
        report = self.check(*planned(*texts))
        return [(gap.line, gap.kind, gap.reason, gap.table, gap.columns, gap.declared_in) for gap in report.gaps]


class ReasonTests(GapTestCase):
    def test_resolved_references_have_no_gaps(self):
        report = self.check(*planned("CREATE TABLE item (id int);", "CREATE INDEX ix ON item (id);"))
        self.assertEqual((report.sites, report.gaps, report.missing_tables), ((), (), ()))

    def test_missing_and_later_columns_and_tables_are_distinct(self):
        rows = self.rows(
            "CREATE TABLE item (id int);",
            "CREATE INDEX a ON item (late);\nCREATE INDEX b ON item (id, never);\n"
            "CREATE INDEX c ON future (id);\nCREATE INDEX d ON absent (id);",
            "ALTER TABLE item ADD late int;\nCREATE TABLE future (id int);",
        )
        self.assertEqual(rows, [
            (1, "index", "outside_visibility", ("app", "item"), ("late",), ("2.sql",)),
            (2, "index", "missing_column", ("app", "item"), ("never",), ("0.sql",)),
            (3, "index", "outside_visibility", ("app", "future"), ("id",), ("2.sql",)),
            (4, "index", "missing_table", ("app", "absent"), ("id",), ()),
        ])

    def test_a_later_column_is_not_a_missing_table(self):
        report = self.check(*planned("CREATE TABLE item (id int);", "CREATE INDEX a ON item (late);",
                                     "ALTER TABLE item ADD late int;"))
        self.assertEqual([gap.subject for gap in report.gaps], ["column"])
        self.assertEqual(report.missing_tables, ())

    def test_foreign_keys_name_the_side_that_lacks_a_column(self):
        rows = self.rows("CREATE TABLE parent (id int);",
                         "CREATE TABLE child (\n id int,\n FOREIGN KEY (lost) REFERENCES parent (code)\n);")
        self.assertEqual(rows, [
            (3, "foreign_key", "missing_column", ("app", "child"), ("lost",), ("1.sql",)),
            (3, "foreign_key", "missing_column", ("app", "parent"), ("code",), ("0.sql",)),
        ])

    def test_duplicate_declarations_are_ambiguous(self):
        report = self.check(*planned("CREATE TABLE item (id int);", "CREATE TABLE item (id int);",
                                     "CREATE INDEX ix ON item (id);"))
        self.assertEqual([(gap.reason, gap.declared_in) for gap in report.gaps], [("ambiguous", ("0.sql", "1.sql"))])
        self.assertEqual(report.missing_tables, ())

    def test_a_lost_search_path_is_not_a_missing_table(self):
        report = self.check(*planned("CREATE TABLE item (id int);", "RESET ALL;\nCREATE INDEX ix ON item (id);"))
        self.assertEqual([(gap.reason, gap.table) for gap in report.gaps], [("uncertain_schema", ("item",))])
        self.assertEqual(report.missing_tables, ())

    def test_another_dialect_is_not_a_missing_table(self):
        files = {"mysql/a.sql": "CREATE TABLE item (id int);", "oracle/b.sql": "CREATE INDEX ix ON item (id);"}
        report = self.check(files, SqlPlan((SqlDatabase(tuple(files)),)))
        self.assertEqual([(gap.reason, gap.declared_in) for gap in report.gaps], [("other_dialect", ("mysql/a.sql",))])
        self.assertEqual(report.missing_tables, ())

    def test_unread_column_lists_do_not_prove_a_missing_column(self):
        rows = self.rows(
            "CREATE TABLE made AS SELECT 1 AS id;\nCREATE VIEW seen AS SELECT 1 AS id;",
            "CREATE INDEX a ON made (id);\n"
            "CREATE TABLE child (ref int REFERENCES seen (id));\n"
            "CREATE TABLE twin (own int, LIKE made);\n"
            "CREATE INDEX b ON twin (id);",
        )
        self.assertEqual([(row[0], row[2]) for row in rows],
                         [(1, "unknown_columns"), (2, "unknown_columns"), (4, "unknown_columns")])


class LikeTests(GapTestCase):
    def test_a_missing_source_leaves_the_copied_columns_unknown(self):
        rows = self.rows("SELECT 1;", "CREATE TABLE twin (own int, LIKE gone);\nCREATE INDEX ix ON twin (id);")
        self.assertEqual([row[:4] for row in rows], [
            (1, "like", "missing_table", ("app", "gone")),
            (2, "index", "unknown_columns", ("app", "twin")),
        ])

    def test_a_source_declared_later_in_the_file_is_outside_visibility(self):
        rows = self.rows("SELECT 1;", "CREATE TABLE twin (LIKE item);\nCREATE TABLE item (id int);")
        self.assertEqual(rows, [(1, "like", "outside_visibility", ("app", "item"), (), ("1.sql",))])

    def test_a_dropped_source_is_unproven(self):
        rows = self.rows("CREATE TABLE item (id int);\nDROP TABLE item;", "CREATE TABLE twin (LIKE item);")
        self.assertEqual(rows, [(1, "like", "unproven_source", ("app", "item"), (), ("0.sql",))])

    def test_only_the_open_source_is_reported(self):
        rows = self.rows("CREATE TABLE item (id int);", "CREATE TABLE twin (LIKE item, LIKE gone);")
        self.assertEqual([row[3] for row in rows], [("app", "gone")])


class RequirementTests(GapTestCase):
    def test_needed_columns_are_merged_per_table(self):
        report = self.check(*planned(
            "SELECT 1;",
            "CREATE INDEX ix ON gone (id, label);\n"
            "CREATE TABLE child (parent int REFERENCES gone (code));\n"
            "ALTER TABLE gone ADD COLUMN extra int, ADD FOREIGN KEY (extra, owner) REFERENCES child (parent, parent);\n"
            "CREATE TABLE twin (LIKE gone);",
        ))
        self.assertEqual([gap.kind for gap in report.gaps], ["index", "foreign_key", "alter", "like"])
        (need,) = report.missing_tables
        self.assertEqual((need.database, need.table, need.reason), (0, ("app", "gone"), "missing_table"))
        # A column that the ALTER itself adds is not required beforehand.
        self.assertEqual(need.columns, ("code", "id", "label", "owner"))
        self.assertEqual(need.sites, tuple(("1.sql", line) for line in (1, 2, 3, 4)))

    def test_requirements_are_separate_for_each_database(self):
        files = {
            "a.sql": "CREATE TABLE shared (id int);\nCREATE INDEX z ON absent (code);",
            "b.sql": "CREATE INDEX x ON shared (id);\nCREATE INDEX y ON absent (id);",
        }
        plan = SqlPlan(tuple(SqlDatabase((path,), default_schema="app") for path in files))
        needs = self.check(files, plan).missing_tables
        self.assertEqual([(need.database, need.table, need.reason, need.columns, need.declared_in) for need in needs], [
            (0, ("app", "absent"), "missing_table", ("code",), ()),
            (1, ("app", "absent"), "missing_table", ("id",), ()),
            (1, ("app", "shared"), "outside_visibility", ("id",), ("a.sql",)),
        ])

    def test_every_repeated_alter_line_is_a_site(self):
        files, plan = planned("SELECT 1;", "ALTER TABLE gone DISABLE TRIGGER x;\n" * 3)
        report = sql_reference_gaps(files, sql_plan=plan)
        self.assertEqual(report.sites, (("1.sql", 1), ("1.sql", 2), ("1.sql", 3)))
        self.assertEqual(report.unresolved, entity_report(files, sql_plan=plan)[1].unresolved)


class InputTests(GapTestCase):
    def test_files_outside_the_plan_are_ignored(self):
        files, plan = planned("CREATE INDEX ix ON gone (id);")
        expected = sql_reference_gaps(files, sql_plan=plan)
        files["other.sql"] = "CREATE TABLE app.gone (id int);\nCREATE INDEX iy ON lost (id);"
        self.assertEqual(sql_reference_gaps(files, sql_plan=plan), expected)

    def test_literals_never_reach_the_report(self):
        report = self.check(*planned("CREATE TABLE item (note text DEFAULT 'private words');\n"
                                     "CREATE INDEX ix ON item (absent) WHERE note = 'other words';"))
        self.assertEqual(report.unresolved, 1)
        self.assertNotIn("words", repr(report))

    def test_missing_plan_files_are_rejected(self):
        files, plan = planned("SELECT 1;", "SELECT 1;")
        del files["1.sql"]
        with self.assertRaises(ValueError) as caught:
            sql_reference_gaps(files, sql_plan=plan)
        self.assertNotIsInstance(caught.exception, SqlGapsIncompleteError)

    def test_analysis_limits_fail_instead_of_returning_a_partial_report(self):
        files, plan = planned("CREATE TABLE item (id int);\nCREATE INDEX ix ON item (id);")
        for name, value in (("MAX_ENTITIES", 1), ("MAX_SQL_CHARS", 5), ("MAX_TOTAL_CHARS", 5)):
            with self.subTest(limit=name), patch.object(entities, name, value):
                with self.assertRaises(SqlGapsIncompleteError):
                    sql_reference_gaps(files, sql_plan=plan)
        with patch("octryx_code_intelligence.sql_tokens.MAX_STATEMENT_TOKENS", 5):
            with self.assertRaises(SqlGapsIncompleteError):
                sql_reference_gaps(files, sql_plan=plan)

    def test_unrecorded_repeats_fail(self):
        files, plan = planned("ALTER TABLE gone DISABLE TRIGGER x;\n" * 10)
        with patch.object(entities, "MAX_ENTITIES", 3), self.assertRaises(SqlGapsIncompleteError):
            sql_reference_gaps(files, sql_plan=plan)


if __name__ == "__main__":
    unittest.main()
