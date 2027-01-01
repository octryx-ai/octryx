"""Unresolved SQL sites are counted apart from the graph rows and their limits."""

import unittest
from unittest.mock import patch

from octryx_code_intelligence import entities
from octryx_code_intelligence.entities import entity_report

ENTITY_LIMIT = "entity limit reached; remaining declarations were not recorded"
SQL_LIMIT = "SQL declaration limit reached"
BARE_ALTER = "ALTER TABLE missing DISABLE TRIGGER something;\n"
MISSING_INDEX = "CREATE INDEX i ON missing (id);\n"


def report(files, **limits):
    with patch.multiple(entities, **{"MAX_ENTITIES": entities.MAX_ENTITIES, **limits}):
        graph, diagnostics = entity_report(files)
    return graph, (diagnostics.unresolved, diagnostics.incomplete)


class RepeatedSiteTests(unittest.TestCase):
    def test_cutting_a_statement_marks_the_count_incomplete(self):
        with patch("octryx_code_intelligence.sql_tokens.MAX_STATEMENT_TOKENS", 5):
            _, (_, incomplete) = report({"a.sql": "CREATE TABLE a (id INT, value INT);"})
        self.assertTrue(incomplete)

    def test_every_bare_alter_line_is_counted_once(self):
        same_line = BARE_ALTER.strip() + BARE_ALTER
        graph, counts = report({"a.sql": BARE_ALTER * 3 + same_line, "b.sql": BARE_ALTER})
        self.assertEqual(counts, (5, False))
        self.assertEqual(graph["warnings"], ["unresolved SQL reference: b.sql:1", "unresolved SQL reference: a.sql:1"])

    def test_every_duplicate_index_line_is_counted(self):
        graph, counts = report({"a.sql": MISSING_INDEX * 3})
        self.assertEqual(counts, (3, False))
        self.assertEqual(sum(node["node_type"] == "index" for node in graph["nodes"]), 1)
        self.assertEqual(graph["warnings"], ["unresolved SQL reference: a.sql:1"])

    def test_resolved_repeats_are_not_counted(self):
        files = {
            "a.sql": "ALTER TABLE item DISABLE TRIGGER x;\n" * 9 + "CREATE INDEX i ON item (id);\n" * 2,
            "b.sql": "CREATE TABLE item (id int);\n",
        }
        self.assertEqual(report(files)[1], (0, False))
        # Repeats beyond their budget hide nothing when the table is resolved.
        self.assertEqual(report(files, MAX_ENTITIES=4)[1], (0, False))

    def test_unresolved_repeats_beyond_their_budget_are_flagged(self):
        graph, counts = report({"a.sql": BARE_ALTER * 10}, MAX_ENTITIES=3)
        self.assertEqual(counts, (4, True))
        self.assertEqual(graph["warnings"], ["unresolved SQL reference: a.sql:1"])

    def test_count_matches_the_graph_for_columns_and_foreign_keys(self):
        text = (
            "CREATE TABLE a (id int);\nCREATE VIEW v AS SELECT 1;\n"
            "CREATE TABLE b (\n id int REFERENCES a (id),\n x int REFERENCES a (none),\n"
            " y int REFERENCES gone (id)\n);\n"
            "CREATE INDEX i ON a (none);\nCREATE INDEX j ON v (none);\nCREATE INDEX k ON b (late);\n"
            "ALTER TABLE b ADD COLUMN late int;\n"
        )
        graph, counts = report({"a.sql": text})
        self.assertEqual(counts, (3, False))
        self.assertEqual(sorted(graph["warnings"]), [f"unresolved SQL reference: a.sql:{line}" for line in (5, 6, 8)])


class LimitTests(unittest.TestCase):
    SQL = "CREATE TABLE item (id int);\nCREATE INDEX i ON item (id);\nCREATE INDEX j ON missing (id);\n"

    def test_configuration_keys_do_not_stop_the_count(self):
        files = {"a.ini": "a=1\nb=2\nc=3\nd=4\n", "b.sql": self.SQL}
        for limits in ({"MAX_ENTITIES": 3}, {"MAX_EDGES": 3}):
            with self.subTest(limits=limits):
                graph, counts = report(files, **limits)
                self.assertEqual(counts, (1, False))
                self.assertEqual(len(graph["edges"]), 3)
                self.assertEqual({node["node_type"] for node in graph["nodes"]}, {"config_key"})
                self.assertEqual(graph["warnings"], [ENTITY_LIMIT])

    def test_sql_rows_do_not_stop_the_count(self):
        for limits in ({"MAX_ENTITIES": 3}, {"MAX_EDGES": 1}):
            with self.subTest(limits=limits):
                graph, counts = report({"a.sql": self.SQL}, **limits)
                self.assertEqual(counts, (1, False))
                self.assertLessEqual(len(graph["nodes"]), 3)
                self.assertLessEqual(len(graph["edges"]), limits.get("MAX_EDGES", 100))
                self.assertEqual(graph["warnings"], [ENTITY_LIMIT])

    def test_dropped_tables_are_flagged_and_not_counted_as_missing(self):
        text = f"{MISSING_INDEX}CREATE INDEX j ON later (id);\nCREATE TABLE later (id int);\n{MISSING_INDEX}"
        graph, counts = report({"a.sql": text}, MAX_ENTITIES=2)
        self.assertEqual(counts, (1, True))
        self.assertLessEqual(len(graph["nodes"]), 2)

    def test_dropped_columns_are_flagged_and_not_counted_as_missing(self):
        text = "CREATE TABLE t (id int);\nCREATE INDEX i ON t (late);\nALTER TABLE t ADD COLUMN late int;\n"
        self.assertEqual(report({"a.sql": text}, MAX_ENTITIES=2)[1], (0, True))

    def test_exactly_the_declaration_limit_is_complete(self):
        graph, counts = report({"a.sql": MISSING_INDEX * 2}, MAX_ENTITIES=2)
        self.assertEqual(counts, (2, False))
        self.assertNotIn(SQL_LIMIT, graph["warnings"])

    def test_unread_sql_files_are_flagged(self):
        files = {"a.sql": MISSING_INDEX, "b.sql": self.SQL}
        for limit in ("MAX_SQL_CHARS", "MAX_TOTAL_CHARS"):
            with self.subTest(limit=limit):
                self.assertEqual(report(files, **{limit: len(MISSING_INDEX)})[1], (1, True))
        with patch("octryx_code_intelligence.resources.MAX_FILES", 1):
            self.assertEqual(report(files)[1], (1, True))

    def test_unread_configuration_does_not_affect_the_count(self):
        files = {"a.sql": MISSING_INDEX, "b.ini": "a=1\n" * 20}
        self.assertEqual(report(files, MAX_FILE_CHARS=40)[1], (1, False))


if __name__ == "__main__":
    unittest.main()
