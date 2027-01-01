"""Regression tests for portable plans and dialect-specific column origins."""

import copy
import pickle
import unittest
from dataclasses import asdict

from octryx_code_intelligence import SqlDatabase, SqlPlan
from octryx_code_intelligence.entities import entity_report


class PlanReviewTests(unittest.TestCase):
    def test_worker_copy_rebuilds_visibility_from_public_inputs(self):
        plan = SqlPlan((SqlDatabase(("base.sql",), ("update.sql",)),))
        for clone in (copy.deepcopy(plan), pickle.loads(pickle.dumps(plan))):
            self.assertEqual(plan, clone)
            self.assertFalse(clone.visible("base.sql", "update.sql"))
            self.assertEqual(set(asdict(clone)), {"databases"})

    def test_parallel_dialects_keep_their_own_added_columns(self):
        first, second = "postgres/add.sql", "mssql/add.sql"
        plan = SqlPlan((SqlDatabase(("base.sql",), (first, second)),))
        stmt = "ALTER TABLE app.item ADD label text;\nCREATE INDEX ix ON app.item(label);"
        for selected in (plan, None):
            for padded in (first, second):
                files = {"base.sql": "CREATE TABLE app.item(id int);", first: stmt, second: stmt}
                files[padded] += "\n-- padding"
                graph, diag = entity_report(files, sql_plan=selected)
                self.assertEqual(diag.unresolved, 0)
                paths = {n["id"]: n["path"] for n in graph["nodes"]}
                links = [(paths[e["source_node_id"]], paths[e["target_node_id"]])
                         for e in graph["edges"] if e["relation"] == "indexes"]
                self.assertCountEqual(links, [(p, target) for p in (first, second) for target in ("base.sql", p)])
