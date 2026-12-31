"""Selecting SQL declarations must not hide unrelated resources or archive file nodes."""

import unittest

from octryx_code_intelligence import Snapshot, SqlDatabase, SqlPlan
from octryx_code_intelligence.graph_assembly import code_graph, portable_graph


class SqlSelectionTests(unittest.TestCase):
    def test_only_planned_sql_contributes_declarations(self):
        files = {"old.SQL": "CREATE TABLE past (id int); CREATE INDEX ix ON absent(id);",
                 "now.sql": "CREATE TABLE present (id int);", "a.ini": "x=1"}
        rows = [{"path": p, "size_bytes": len(t)} for p, t in files.items()]
        plan = SqlPlan((SqlDatabase(("now.sql",)),))
        opts = {"sql_plan": plan, "planned_sql_only": True}
        self.assertEqual(
            code_graph([], {}, rows, files, sql_plan=plan)["resource_diagnostics"]["unresolved_sql_count"], 1
        )
        native = code_graph([], {}, rows, files, **opts)
        self.assertEqual(native["resource_diagnostics"]["unresolved_sql_count"], 0)
        for graph in (portable_graph(files, **opts), Snapshot.from_files("repo", "rev", files, **opts).as_dict()):
            names = {n.get("qualified_name") for n in graph["nodes"]}
            self.assertNotIn("past", names)
            self.assertIn("present", names)
            self.assertEqual({n["path"] for n in graph["nodes"] if n["id"].startswith("file:")}, set(files))
            self.assertTrue(any(n["path"] == "a.ini" and not n["id"].startswith("file:") for n in graph["nodes"]))

    def test_selection_requires_a_plan(self):
        with self.assertRaises(ValueError):
            portable_graph({}, planned_sql_only=True)

    def test_selected_declarations_survive_unrelated_file_limits(self):
        from unittest.mock import patch

        files = {"a.ini": "a=1", "b.ini": "b=2", "z.sql": "CREATE TABLE present (id int);"}
        plan = SqlPlan((SqlDatabase(("z.sql",)),))
        resources = [{"path": p, "size_bytes": len(text)} for p, text in files.items()]
        with patch("octryx_code_intelligence.resources.MAX_FILES", 2):
            graph = code_graph([], {}, resources, files, sql_plan=plan, planned_sql_only=True)
        self.assertTrue(any(n["kind"] == "table" for n in graph["nodes"]))
        self.assertTrue(graph["resource_diagnostics"]["scan_incomplete"])

    def test_unselected_sql_cannot_import_another_file(self):
        files = {"past.sql": "\\i now.sql", "now.sql": "CREATE TABLE present (id int);"}
        graph = portable_graph(files, sql_plan=SqlPlan((SqlDatabase(("now.sql",)),)), planned_sql_only=True)
        self.assertFalse(any(e["source_node_id"] == "file:past.sql" for e in graph["edges"]))

    def test_bom_in_manifest(self):
        from octryx_code_intelligence import load_sql_plan

        plan = load_sql_plan('\ufeff{"version":1,"databases":[{"baseline":["base.sql"]}]}', {"base.sql": ""})
        self.assertEqual(plan.databases[0].baseline, ("base.sql",))
