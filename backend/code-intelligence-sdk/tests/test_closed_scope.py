"""Names whose search path was lost are matched inside their own file only."""

import unittest

from octryx_code_intelligence.entities import entity_report

SET = "SET search_path TO app;"
TABLE = "CREATE TABLE t (id int);"
INDEX = "CREATE INDEX i ON t (id);"
LOST = f"{SET}\nSET search_path TO app, public;\n"


def links(files, relation="indexes"):
    """Return the paths of the linked tables and columns, and the number of unresolved sites."""
    graph, diagnostics = entity_report(files)
    paths = {node["id"]: node["path"] for node in graph["nodes"]}
    targets = {paths[e["target_node_id"]] for e in graph["edges"] if e["relation"] == relation}
    return targets, diagnostics.unresolved


class ClosedScopeTests(unittest.TestCase):
    def test_a_lost_scope_does_not_match_another_file(self):
        for change in ("SET search_path TO app, public;", "RESET search_path;", "ROLLBACK;"):
            with self.subTest(change=change):
                files = {"a.sql": f"{SET}\n{TABLE}\n{change}\n{INDEX}\n", "b.sql": TABLE}
                self.assertEqual(links(files), (set(), 1))

    def test_a_table_on_the_line_of_the_assignment_keeps_the_next_line_open(self):
        for other in (TABLE, "CREATE TABLE app.t (id int);"):
            with self.subTest(other=other):
                files = {"a.sql": f"{SET} {TABLE}\n{INDEX}\n", "b.sql": other}
                self.assertEqual(links(files), (set(), 1))

    def test_a_reference_on_the_line_of_the_assignment_stays_open(self):
        self.assertEqual(links({"a.sql": f"{SET} {INDEX}\n", "b.sql": TABLE}), (set(), 1))

    def test_alter_and_foreign_keys_stay_open(self):
        alter = "ALTER TABLE t ADD COLUMN note text;\n"
        self.assertEqual(links({"a.sql": LOST + alter, "b.sql": TABLE}, "alters"), (set(), 1))
        child = "CREATE TABLE child (id int REFERENCES t (id));\n"
        self.assertEqual(links({"a.sql": LOST + child, "b.sql": TABLE}, "references"), (set(), 1))

    def test_a_table_declared_after_the_loss_is_no_target_for_other_files(self):
        files = {"a.sql": f"{SET} {TABLE}\n", "b.sql": INDEX}
        self.assertEqual(links(files), (set(), 1))
        # The uncertain candidate must not be skipped in favor of another one either.
        self.assertEqual(links({**files, "c.sql": TABLE}), (set(), 1))


class PreservedMatchTests(unittest.TestCase):
    def test_an_exact_local_table_is_still_linked(self):
        files = {"a.sql": f"{LOST}{TABLE}\n{INDEX}\n", "b.sql": TABLE}
        self.assertEqual(links(files), ({"a.sql"}, 0))

    def test_written_schemas_still_match_other_files(self):
        files = {"a.sql": f"{LOST}CREATE INDEX i ON app.t (id);\n", "b.sql": "CREATE TABLE app.t (id int);"}
        self.assertEqual(links(files), ({"b.sql"}, 0))

    def test_an_active_scope_still_matches_other_files(self):
        files = {"a.sql": f"{SET}\n{INDEX}\n", "b.sql": f"{SET}\n{TABLE}\n"}
        self.assertEqual(links(files), ({"b.sql"}, 0))

    def test_names_before_the_first_scope_still_match_other_files(self):
        files = {"a.sql": f"{INDEX}\n{SET}\nRESET ALL;\n", "b.sql": TABLE}
        self.assertEqual(links(files), ({"b.sql"}, 0))

    def test_an_uncertain_table_of_another_dialect_is_ignored(self):
        files = {"a.sql": f"{SET} {TABLE}\n", "mssql/b.sql": INDEX, "mssql/c.sql": TABLE}
        self.assertEqual(links(files), ({"mssql/c.sql"}, 0))


if __name__ == "__main__":
    unittest.main()
