"""Planned PostgreSQL migrations use the declarations visible at each step."""

import unittest

from octryx_code_intelligence import SqlDatabase, SqlPlan
from octryx_code_intelligence.entities import entity_report


def report(*texts):
    files = {f"{i}.sql": text for i, text in enumerate(texts)}
    db = SqlDatabase(("0.sql",), tuple(files)[1:], default_schema="app")
    return entity_report(files, sql_plan=SqlPlan((db,)))


class ProjectionTests(unittest.TestCase):
    def test_guarded_fallback_does_not_displace_the_existing_table(self):
        graph, diag = report("CREATE TABLE app.item (id int, label text);",
                             "CREATE TABLE IF NOT EXISTS item (id int, unused text);",
                             "CREATE INDEX by_label ON item(label); CREATE INDEX other ON item(unused);")
        self.assertEqual(diag.unresolved, 1)
        self.assertFalse(any(n["name"] == "unused" and n["node_type"] == "column" for n in graph["nodes"]))
        self.assertTrue(any(e["source_node_id"] == "file:1.sql" and e["relation"] == "references"
                            for e in graph["edges"]))

    def test_unguarded_duplicates_stay_ambiguous(self):
        _, diag = report("CREATE TABLE item (id int);", "CREATE TABLE item (id int);",
                         "CREATE INDEX ix ON item(id);")
        self.assertEqual(diag.unresolved, 1)

    def test_like_copies_only_columns_at_creation(self):
        graph, diag = report("CREATE TABLE app.item (id int);",
                             "ALTER TABLE item ADD label text;",
                             "CREATE TABLE copy (LIKE app.item INCLUDING DEFAULTS);",
                             "ALTER TABLE item ADD future text;",
                             "CREATE INDEX ix ON copy(id, label); CREATE INDEX iy ON copy(future);")
        self.assertEqual(diag.unresolved, 1)
        nodes = {n["id"]: n["qualified_name"] for n in graph["nodes"]}
        self.assertIn(("app.copy", "app.item"), {(nodes.get(e["source_node_id"]), nodes.get(e["target_node_id"]))
                      for e in graph["edges"] if e["relation"] == "references"})
        self.assertIn("app.copy.label", nodes.values())

    def test_like_cannot_use_future_or_ambiguous_tables(self):
        for earlier in ("", "CREATE TABLE item (id int);"):
            _, diag = report(earlier, "CREATE TABLE item (id int);" if earlier else "",
                             "CREATE TABLE copy (LIKE item); CREATE INDEX ix ON copy(id);",
                             "CREATE TABLE item (id int);")
            self.assertGreater(diag.unresolved, 0)

    def test_drop_and_rename_invalidate_a_fallback(self):
        for change in (
            "DROP TABLE item;",
            "ALTER TABLE item RENAME TO archived;",
            "ALTER TABLE item SET SCHEMA archive;",
        ):
            graph, _ = report("CREATE TABLE item (id int);", change,
                              "CREATE TABLE IF NOT EXISTS item (label text);")
            self.assertTrue(any(n["path"] == "2.sql" and n["name"] == "label" for n in graph["nodes"]))

    def test_no_copy_from_removed_columns_or_uncertain_schema(self):
        for change in ("DROP COLUMN label", "RENAME COLUMN label TO title"):
            graph, diag = report("CREATE TABLE item (id int, label text);", f"ALTER TABLE item {change};",
                                 "CREATE TABLE copy (LIKE item); CREATE INDEX ix ON copy(label);")
            self.assertTrue(diag.unresolved)
            self.assertEqual([n["node_type"] for n in graph["nodes"] if n["qualified_name"] == "app.copy.label"],
                             ["column_reference"])
        graph, diag = report("RESET ALL;\nCREATE TABLE item(id int);", "RESET ALL;\nCREATE TABLE copy (LIKE item);")
        self.assertTrue(diag.unresolved)

    def test_repeated_guard_uses_original(self):
        _, diag = report("CREATE TABLE item (id int);\nCREATE TABLE IF NOT EXISTS item (id int);",
                         "CREATE TABLE copy (LIKE item); CREATE INDEX ix ON copy(id);")
        self.assertEqual(diag.unresolved, 0)

    def test_baseline_file_order_does_not_change_migration_columns(self):
        files = {"a.sql": "ALTER TABLE item ADD label text;", "b.sql": "CREATE TABLE item (id int);",
                 "c.sql": "CREATE TABLE copy (LIKE item); CREATE INDEX ix ON copy(label);"}
        for pair in (("a.sql", "b.sql"), ("b.sql", "a.sql")):
            plan = SqlPlan((SqlDatabase(pair, ("c.sql",), default_schema="app"),))
            self.assertEqual(entity_report(files, sql_plan=plan)[1].unresolved, 0)

    def test_conditional_definition_cannot_prove_presence(self):
        graph, _ = report("DO $$ BEGIN IF enabled THEN CREATE TABLE item(old int); END IF; END $$;",
                          "CREATE TABLE IF NOT EXISTS item(id int);")
        self.assertIn("app.item.id", {n["qualified_name"] for n in graph["nodes"]})

    def test_uppercase_quoted_name_is_distinct(self):
        graph, _ = report("CREATE TABLE item(id int);", 'CREATE TABLE IF NOT EXISTS "ITEM"(label text);')
        self.assertIn("app.ITEM.label", {n["qualified_name"] for n in graph["nodes"]})

    def test_comments_inside_literals_do_not_disable_guards(self):
        _, diag = report("CREATE TABLE item(id int);",
                         "INSERT INTO t VALUES ('a/*'), ('b/*'); CREATE TABLE IF NOT EXISTS item(unused int);",
                         "CREATE INDEX ix ON item(unused);")
        self.assertEqual(diag.unresolved, 1)

    def test_catalog_initialization_is_a_static_source(self):
        body = """DO $$ BEGIN
        PERFORM * FROM information_schema.tables WHERE upper(table_name) = upper('ITEM');
        IF NOT FOUND THEN CREATE TABLE item(id int); END IF; END $$;"""
        for start in (body, "DROP TABLE IF EXISTS item;\nCREATE TABLE item(id int);"):
            _, diag = report(start, "CREATE TABLE copy(LIKE item); CREATE INDEX ix ON copy(id);")
            self.assertEqual(diag.unresolved, 0)
        _, diag = report(body.replace("'ITEM'", "'OTHER'"), "CREATE TABLE copy(LIKE item);")
        self.assertEqual(diag.unresolved, 1)

    def test_readded_column_is_visible(self):
        _, diag = report("CREATE TABLE item(id int);", "ALTER TABLE item DROP COLUMN id;",
                         "ALTER TABLE item ADD COLUMN id int;",
                         "CREATE TABLE copy(LIKE item); CREATE INDEX ix ON copy(id);")
        self.assertEqual(diag.unresolved, 0)

    def test_static_execute_checks_target_before_using_guard(self):
        body = """DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM information_schema.tables
        WHERE table_schema = 'app' AND table_name = 'item') THEN
        EXECUTE 'CREATE TABLE app.item(id int)'; END IF; END $$;"""
        for name, unresolved in (("item", 0), ("other", 1)):
            _, diag = report("SELECT 1;", body.replace("'item'", f"'{name}'"),
                             "CREATE TABLE app.copy(LIKE app.item);")
            self.assertEqual(diag.unresolved, unresolved)
