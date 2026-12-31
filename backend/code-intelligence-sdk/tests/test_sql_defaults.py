"""SQL Server default constraints refer to columns. They do not declare them."""

import unittest

from octryx_code_intelligence import SqlDatabase, SqlPlan
from octryx_code_intelligence.entities import entity_report
from octryx_code_intelligence.sql_gaps import sql_reference_gaps


def scan(text):
    path = "mssql/migration.sql"
    files = {path: text}
    plan = SqlPlan((SqlDatabase(migrations=(path,)),))
    graph, diagnostics = entity_report(files, sql_plan=plan)
    report = sql_reference_gaps(files, sql_plan=plan)
    assert report.unresolved == diagnostics.unresolved
    return graph, report


class DefaultTests(unittest.TestCase):
    def test_columns_are_required_even_for_repeated_alters(self):
        _, report = scan("ALTER TABLE item ADD CONSTRAINT a DEFAULT 'FOR other' FOR [label]\nGO\n"
                         "ALTER TABLE item ADD CONSTRAINT b DEFAULT ((0)) FOR price WITH VALUES\nGO")
        self.assertEqual(report.unresolved, 2)
        self.assertEqual(report.missing_tables[0].columns, ("label", "price"))

    def test_missing_column_is_not_silently_satisfied_by_table(self):
        _, report = scan("CREATE TABLE item (id int);\nALTER TABLE item ADD CONSTRAINT a DEFAULT 1 FOR flag;")
        self.assertEqual([(g.reason, g.columns) for g in report.gaps], [("missing_column", ("flag",))])

    def test_reference_targets_the_declared_column(self):
        graph, report = scan("CREATE TABLE item (id int);\nALTER TABLE item ADD CONSTRAINT df DEFAULT 0 FOR id;")
        self.assertEqual(report.unresolved, 0)
        col = next(n for n in graph["nodes"] if n["qualified_name"] == "item.id")
        self.assertTrue(any(e["target_node_id"] == col["id"] and e["relation"] == "references"
                            for e in graph["edges"]))

    def test_string_is_not_a_column_reference(self):
        _, report = scan("ALTER TABLE item ADD CONSTRAINT df DEFAULT 'FOR other';")
        self.assertEqual(report.missing_tables[0].columns, ())

    def test_adjacent_alters_and_list_items_refer_to_their_own_tables(self):
        graph, report = scan("CREATE TABLE a(x int,y int); CREATE TABLE b(y int);\n"
                             "ALTER TABLE a ADD CONSTRAINT dx DEFAULT 0 FOR x\n"
                             "ALTER /*separator*/ TABLE b ADD CONSTRAINT dy DEFAULT 0 FOR y\nEND;")
        labels = {n["id"]: n["qualified_name"] for n in graph["nodes"]}
        self.assertEqual({labels[e["target_node_id"]] for e in graph["edges"] if e["relation"] == "references"},
                         {"a.x", "b.y"})
        self.assertFalse(report.gaps)

    def test_defaults_after_multiple_added_columns(self):
        graph, report = scan("CREATE TABLE t(id int); ALTER TABLE t ADD x int, y int;\n"
                             "ALTER TABLE t ADD CONSTRAINT dx DEFAULT 0 FOR x, CONSTRAINT dz DEFAULT 1 FOR z;\n"
                             "ALTER TABLE t ADD DEFAULT 0 FOR y END;")
        self.assertEqual([g.columns for g in report.gaps], [("z",)])
        self.assertNotIn("t.DEFAULT", {n["qualified_name"] for n in graph["nodes"]})

    def test_column_after_truncation_is_not_proven_missing(self):
        from octryx_code_intelligence.sql_entities import SqlStatements
        statements = SqlStatements(2)
        statements.read(
            "mssql/a.sql", "CREATE TABLE t(id int); ALTER TABLE t ADD DEFAULT 0 FOR x; ALTER TABLE t ADD x int;"
        )
        self.assertEqual(statements.unresolved(), (0, True))
