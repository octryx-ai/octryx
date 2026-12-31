"""Exercise explicit SQL scope and deployment bindings through the SDK entry points."""

import unittest

from octryx_code_intelligence.graph_assembly import code_graph, portable_graph


def build(files, **options):
    resources = [{"path": path, "size_bytes": len(text)} for path, text in files.items()]
    return code_graph([], {}, resources, files, **options)


class MigrationReferenceTests(unittest.TestCase):
    def test_guarded_ddl_and_index_are_linked_only_in_the_explicit_schema(self):
        files = {
            "base.sql": """SET search_path TO blue;
DO
$$
BEGIN
    IF NOT FOUND THEN
        CREATE TABLE item (id integer);
    END IF;
END;
$$
LANGUAGE plpgsql;
SET search_path TO blue;
DO $patch$
DECLARE
    enabled boolean := true;
BEGIN
    IF enabled THEN
        ALTER TABLE item ADD COLUMN label text;
    END IF;
END;
$patch$ LANGUAGE plpgsql;
""",
            "other.sql": "CREATE TABLE green.item (id integer, label text);",
            "indexes.sql": "SET search_path TO blue;\nCREATE INDEX by_label ON item(label);",
        }
        graph = build(files)
        self.assertEqual(graph["resource_diagnostics"]["unresolved_sql_count"], 0)
        rows = portable_graph(files)
        labels = {node["id"]: node["qualified_name"] for node in rows["nodes"] if "qualified_name" in node}
        targets = {labels[e["target_node_id"]] for e in rows["edges"] if e["relation"] == "indexes"}
        self.assertEqual(targets, {"blue.item", "blue.item.label"})
        files["indexes.sql"] = "CREATE INDEX by_label ON item(label);"
        self.assertEqual(build(files)["resource_diagnostics"]["unresolved_sql_count"], 1)

    def test_two_mounts_with_same_basename_need_a_binding(self):
        files = {"a/settings.ini": "input=/mnt/app/rules.json", "one/rules.json": "{}", "two/rules.json": "{}"}
        self.assertEqual(build(files)["resource_diagnostics"]["unresolved_runtime_count"], 1)
        options = {"runtime_roots": {"/mnt/app": "two"}}
        self.assertEqual(build(files, **options)["resource_diagnostics"]["unresolved_runtime_count"], 0)
        rows = portable_graph(files, **options)
        self.assertEqual([edge["target_node_id"] for edge in rows["edges"] if edge["relation"] == "runtime_reference"],
                         ["file:two/rules.json"])

    def test_table_in_an_incompatible_dialect_cannot_satisfy_a_reference(self):
        files = {
            "schema.sql": "SET search_path TO app;\nCREATE TABLE item(id int);",
            "mssql/update.sql": "CREATE INDEX ix ON app.item(id);",
        }
        self.assertEqual(build(files)["resource_diagnostics"]["unresolved_sql_count"], 1)
        self.assertFalse(any(e["relation"] == "indexes" for e in portable_graph(files)["edges"]))

    def test_matching_sql_dialect_can_exclude_an_incompatible_duplicate(self):
        files = {
            "sqlserver/schema.sql": "CREATE TABLE app.item(id int);",
            "base-postgresql.sql": "CREATE TABLE app.item(id int);",
            "update.sql": "SET search_path TO app;\nCREATE INDEX ix ON item(id);",
        }
        graph = portable_graph(files)
        paths = {n["id"]: n["path"] for n in graph["nodes"]}
        self.assertEqual({paths[e["target_node_id"]] for e in graph["edges"] if e["relation"] == "indexes"},
                         {"base-postgresql.sql"})
        files["update.sql"] = "CREATE INDEX ix ON app.item(id);"
        self.assertEqual(build(files)["resource_diagnostics"]["unresolved_sql_count"], 1)

    def test_exclusion_cannot_promote_an_unknown_or_conflicting_target(self):
        for path in ("unknown/schema.sql", "oracle/schema.sql", "postgres/from-mssql.sql"):
            files = {
                "postgres/update.sql": "CREATE INDEX ix ON app.item(id);",
                "mssql/schema.sql": "CREATE TABLE app.item(id int);",
                path: "CREATE TABLE app.item(id int);",
            }
            self.assertEqual(build(files)["resource_diagnostics"]["unresolved_sql_count"], 1)
            self.assertFalse(any(e["relation"] == "indexes" for e in portable_graph(files)["edges"]))

    def test_mixed_hints_do_not_exclude_an_otherwise_unique_match(self):
        for source, target in (("postgres/from-mssql.sql", "base.sql"), ("base.sql", "postgres/from-mssql.sql")):
            files = {source: "CREATE INDEX ix ON app.item(id);", target: "CREATE TABLE app.item(id int);"}
            self.assertEqual(build(files)["resource_diagnostics"]["unresolved_sql_count"], 0)

    def test_snapshot_passes_runtime_bindings(self):
        from octryx_code_intelligence.snapshot import Snapshot

        files = {"app.ini": "input=/mnt/app/rules.json", "one/rules.json": "{}", "two/rules.json": "{}"}
        edges = Snapshot.from_files("repo", "rev", files, runtime_roots={"/mnt/app": "two"}).as_dict()["edges"]
        self.assertEqual([e["target_node_id"] for e in edges if e["relation"] == "runtime_reference"],
                         ["file:two/rules.json"])

    def test_shared_base_does_not_share_dialect_specific_columns(self):
        files = {"base.sql": "CREATE TABLE app.item(id int);",
                 "postgres/add.sql": "ALTER TABLE app.item ADD label text;",
                 "mssql/ix.sql": "CREATE INDEX ix ON app.item(label);"}
        self.assertEqual(build(files)["resource_diagnostics"]["unresolved_sql_count"], 1)
        rows = portable_graph(files)
        columns = {
            n["id"]
            for n in rows["nodes"]
            if n.get("qualified_name") == "app.item.label" and n["path"] == "postgres/add.sql"
        }
        self.assertTrue(columns)
        self.assertFalse(any(e["target_node_id"] in columns for e in rows["edges"] if e["relation"] == "indexes"))
