"""Exercise the same migration visibility through every public graph builder."""

import unittest

from octryx_code_intelligence import Snapshot, SqlDatabase, SqlPlan, runtime_roots_from_mounts
from octryx_code_intelligence.graph_assembly import code_graph, portable_graph


class PlanEntryTests(unittest.TestCase):
    def test_plan_and_mounts_compose_across_entry_points(self):
        files = {
            "base.sql": "CREATE TABLE app.task (id int);",
            "unused.sql": "CREATE TABLE app.task (id int);",
            "update.sql": "CREATE INDEX ix ON app.task(id);",
            "config.ini": "input=/var/lib/config/data.json",
            "blue/data.json": "{}",
            "green/data.json": "{}",
        }
        roots = runtime_roots_from_mounts([{"name": "cfg", "mountPath": "/var/lib/config"}], volumes={"cfg": "green"})
        plan = SqlPlan((SqlDatabase(baseline=("base.sql",), migrations=("update.sql",)),))
        kwargs = {"sql_plan": plan, "runtime_roots": roots}
        resources = [{"path": p, "size_bytes": len(t)} for p, t in files.items()]
        self.assertEqual(code_graph([], {}, resources, files)["resource_diagnostics"]["unresolved_sql_count"], 1)
        diagnostics = code_graph([], {}, resources, files, **kwargs)["resource_diagnostics"]
        self.assertEqual((diagnostics["unresolved_sql_count"], diagnostics["unresolved_runtime_count"]), (0, 0))
        for rows in (portable_graph(files, **kwargs), Snapshot.from_files("repo", "v1", files, **kwargs).as_dict()):
            paths = {n["id"]: n["path"] for n in rows["nodes"]}
            targets = {(e["relation"], paths[e["target_node_id"]]) for e in rows["edges"]
                       if e["relation"] in {"indexes", "runtime_reference"}}
            self.assertEqual(targets, {("indexes", "base.sql"), ("runtime_reference", "green/data.json")})

    def test_missing_baseline_fails_before_linking(self):
        plan = SqlPlan((SqlDatabase(baseline=("missing.sql",), migrations=("update.sql",)),))
        with self.assertRaises(ValueError):
            Snapshot.from_files("repo", "v1", {"update.sql": "ALTER TABLE app.task ADD label text;"}, sql_plan=plan)
