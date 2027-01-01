"""External evidence is isolated from repository discovery and follows the selected profile."""

import json
import unittest

from octryx_code_intelligence import (
    ExternalConfig,
    RuntimeProfile,
    SchemaBinding,
    Snapshot,
    SqlDatabase,
    SqlPlan,
    analyze_external,
    load_external_config,
)

DDL = "CREATE TABLE item(id int, label varchar(10) DEFAULT 'private');"
QUERY = "CREATE INDEX ix ON item(label);"
ANCHOR = "mssql/one.sql"
PLAN = SqlPlan((SqlDatabase(migrations=(ANCHOR,)), SqlDatabase(migrations=("mssql/two.sql",))))
FILES = {ANCHOR: QUERY, "mssql/two.sql": QUERY, "app.ini": "load=/srv/settings.json",
         "blue/settings.json": "", "green/settings.json": ""}
SCHEMA = SchemaBinding("base", ANCHOR, "sqlserver")
CONFIG = load_external_config(json.dumps({
    "version": 1, "schemas": [{"source": "base", "anchor": ANCHOR, "dialect": "sqlserver"}],
    "profiles": [{"name": "blue", "roots": {"/srv": "blue"}, "mounts": [], "volumes": {}},
                 {"name": "green", "mounts": [{"name": "data", "mountPath": "/srv"}], "volumes": {"data": "green"},
                  "roots": {}}],
}))


def run(profile="blue", ddl=DDL, files=FILES):
    return analyze_external("repo", "rev", files, config=CONFIG, profile=profile, schemas={"base": ddl}, sql_plan=PLAN)


class AnalysisTests(unittest.TestCase):
    def test_baseline_and_profile_are_scoped(self):
        for profile in ("blue", "green"):
            result = run(profile)
            self.assertEqual(result.sql.sites, (("mssql/two.sql", 1),))
            self.assertEqual(result.runtime.unresolved, 0)
            data = result.snapshot.as_dict()
            self.assertEqual(Snapshot.from_dict(data).as_dict(), data)
            self.assertNotIn("private", json.dumps(data))
            self.assertNotIn("/srv", json.dumps(data))
            self.assertEqual(result.revision, "rev")
            self.assertEqual(result.profile, profile)
            nodes = {n["id"]: n for n in data["nodes"]}
            self.assertEqual(
                {
                    nodes[e["target_node_id"]]["path"]
                    for e in data["edges"]
                    if e["source_node_id"] == "file:app.ini" and e["target_node_id"].startswith("file:")
                },
                {f"{profile}/settings.json"},
            )
            targets = [nodes[e["target_node_id"]] for e in data["edges"] if e["relation"] == "indexes"]
            self.assertEqual({n["node_type"] for n in targets}, {"table", "column"})
            self.assertEqual({n["path"] for n in targets}, {"_external_sql/sqlserver/base.sql"})
            self.assertEqual(result.external_paths, ("_external_sql/sqlserver/base.sql",))
        self.assertEqual(len(FILES), 5)
        self.assertFalse(PLAN.databases[0].baseline)

    def test_revision_identifies_the_effective_inputs(self):
        original = run().snapshot.revision
        self.assertNotEqual(original, run("green").snapshot.revision)
        self.assertNotEqual(original, run(ddl=DDL + "\n").snapshot.revision)
        self.assertEqual(original, run(files=dict(reversed(list(FILES.items())))).snapshot.revision)

    def test_explicit_selection_and_exact_sources(self):
        for profile in (None, "unknown", ""):
            with self.assertRaises(ValueError):
                run(profile)
        for sources in ({}, {"other": DDL}, {"base": DDL, "extra": DDL}):
            with self.assertRaises(ValueError):
                analyze_external("repo", "rev", FILES, config=CONFIG, profile="blue", sql_plan=PLAN, schemas=sources)
        with self.assertRaises(ValueError):
            analyze_external("repo", "rev", FILES, config=CONFIG, profile="blue", schemas={"base": DDL})

    def test_external_paths_never_become_runtime_targets(self):
        files = {ANCHOR: QUERY, "app.ini": "load=/opt/sqlserver/base.sql"}
        result = analyze_external("repo", "rev", files, config=ExternalConfig(schemas=(SCHEMA,)),
                                  schemas={"base": DDL}, sql_plan=SqlPlan((SqlDatabase(migrations=(ANCHOR,)),)))
        self.assertEqual(result.runtime.unresolved, 1)
        self.assertFalse(result.runtime.gaps[0].candidates)

    def test_profile_without_sql(self):
        config = ExternalConfig(profiles=(RuntimeProfile("dev", {"/srv": "blue"}),))
        result = analyze_external("repo", "rev", {"app.ini": FILES["app.ini"], "blue/settings.json": ""},
                                  config=config, profile="dev")
        self.assertIsNone(result.sql)
        self.assertEqual(result.runtime.unresolved, 0)
        with self.assertRaises(ValueError):
            analyze_external("repo", "rev", FILES, config=config, profile="dev", schemas={"unused": DDL})

    def test_missing_column_stays_open(self):
        result = run(ddl="CREATE TABLE item(id int);")
        self.assertEqual(result.sql.unresolved, 2)
        self.assertIn("missing_column", {g.reason for g in result.sql.gaps})

    def test_native_and_portable_have_identical_evidence(self):
        from octryx_code_intelligence import external_code_graph

        resources = [{"path": path} for path in FILES]
        result = external_code_graph([], {}, resources, FILES, config=CONFIG, profile="blue",
                                     schemas={"base": DDL}, sql_plan=PLAN)
        self.assertEqual(result["resource_diagnostics"]["unresolved_sql_count"], 1)
        self.assertEqual(result["resource_diagnostics"]["unresolved_runtime_count"], 0)
        self.assertNotIn("private", json.dumps(result))
        self.assertEqual(run().snapshot.revision, "rev@" + result["external_context"]["fingerprint"])
        self.assertEqual(len(resources), len(FILES))
        nodes = {n["id"]: n for n in result["nodes"]}
        for edge in result["edges"]:
            self.assertIn(edge["source"], nodes)
            self.assertIn(edge["target"], nodes)
        self.assertEqual({nodes[e["target"]]["kind"] for e in result["edges"] if e["kind"] == "indexes"},
                         {"table", "column"})

    def test_dialect_applies_to_neutral_migration_paths(self):
        config = ExternalConfig(schemas=(SchemaBinding("base", "change.sql", "sqlserver"),))
        files = {"change.sql": "ALTER TABLE item ADD CONSTRAINT df DEFAULT 0 FOR missing;"}
        plan = SqlPlan((SqlDatabase(migrations=("change.sql",)),))
        result = analyze_external("repo", "rev", files, config=config, schemas={"base": DDL}, sql_plan=plan)
        self.assertEqual([gap.columns for gap in result.sql.gaps], [("missing",)])

    def test_profile_and_source_names_must_not_collide_by_case(self):
        with self.assertRaises(ValueError):
            ExternalConfig(schemas=(SCHEMA, SchemaBinding("BASE", ANCHOR, "sqlserver")))
        with self.assertRaises(ValueError):
            ExternalConfig(profiles=(RuntimeProfile("Dev", {}), RuntimeProfile("dev", {})))

    def test_unbound_profile_never_guesses_another_environment(self):
        from octryx_code_intelligence import external_code_graph

        cfg = ExternalConfig(profiles=(RuntimeProfile("blue", {"/srv": "blue"}),))
        files = {"app.ini": "load=/etc/green/options.json", "green/options.json": ""}
        result = analyze_external("repo", "rev", files, config=cfg, profile="blue")
        self.assertEqual(result.runtime.unresolved, 1)
        self.assertEqual(result.runtime.gaps[0].candidates, ("green/options.json",))
        self.assertFalse(any(e["relation"] == "runtime_reference" for e in result.snapshot.as_dict()["edges"]))

        native = external_code_graph([], {}, [{"path": p} for p in files], files, config=cfg, profile="blue")
        self.assertEqual(native["resource_diagnostics"]["unresolved_runtime_count"], 1)
        self.assertFalse(any(e["kind"] == "runtime_reference" for e in native["edges"]))

    def test_both_formats_reject_noncanonical_inventory(self):
        from octryx_code_intelligence import external_code_graph

        files = {"../outside.ini": "load=options.json"}
        with self.assertRaises(ValueError):
            analyze_external("repo", "rev", files, config=ExternalConfig())
        with self.assertRaises(ValueError):
            external_code_graph([], {}, [{"path": p} for p in files], files, config=ExternalConfig())

    def test_unordered_baselines_have_one_identity(self):
        other = SchemaBinding("other", ANCHOR, "sqlserver")
        snapshots = [analyze_external("repo", "rev", FILES, config=ExternalConfig(schemas=bindings),
                                     schemas={"base": DDL, "other": "CREATE TABLE aux(id int);"},
                                     sql_plan=PLAN).snapshot for bindings in ((other, SCHEMA), (SCHEMA, other))]
        self.assertEqual(snapshots[0].revision, snapshots[1].revision)

    def test_excluded_file_keeps_line_coordinates(self):
        data = run(files={**FILES, "excluded.sql": "SELECT 1;\nSELECT 2;"}).snapshot.as_dict()
        node, = [n for n in data["nodes"] if n["path"] == "excluded.sql"]
        self.assertEqual(node["line_end"], 2)

    def test_invalid_text_rejected_before_native_encoding(self):
        with self.assertRaises(ValueError) as raised:
            run(ddl="-- \ud800\n" + DDL)
        self.assertNotIsInstance(raised.exception, UnicodeError)

    def test_sql_limit_preserves_the_partial_snapshot(self):
        from unittest.mock import patch
        with patch("octryx_code_intelligence.sql_tokens.MAX_STATEMENT_TOKENS", 4):
            result = run()
        self.assertTrue(result.incomplete)
        self.assertIsNone(result.sql)
