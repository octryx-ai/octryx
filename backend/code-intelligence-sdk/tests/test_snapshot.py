"""Public API acceptance, with no host or database imports."""

import json
import unittest

from octryx_code_intelligence import Link, Ref, Snapshot, Walk, Workspace, explore


def file(path):
    return {"id": path, "node_type": "file", "path": path, "line_start": 1, "line_end": 5}


def edge(a, b, relation="calls"):
    return {
        "id": a + ":" + b,
        "source_node_id": a,
        "target_node_id": b,
        "relation": relation,
        "confidence": "EXTRACTED",
        "line": 2,
    }


class SnapshotTests(unittest.TestCase):
    def setUp(self):
        self.files = {
            "lib.py": "def parse():\n    return 1\n",
            "api.py": "from lib import parse\ndef handle():\n    return parse()\n",
            "tests/test_api.py": "from api import handle\ndef test_handle():\n    assert handle()==1\n",
        }
        self.snap = Snapshot.from_files("api", "base", self.files)

    def test_real_path_diff_tests_and_roundtrip(self):
        graph = Snapshot.from_dict(json.loads(json.dumps(self.snap.as_dict())))
        result = graph.changes(
            "--- a/lib.py\n+++ b/lib.py\n@@ -2 +2 @@\n-    return 1\n+    return 2\n", expected_revision="base"
        )
        self.assertEqual(result["seed_ids"], graph.impact("parse")["seed_ids"])
        chain = next(p for p in result["paths"] if p["node_id"].startswith("symbol:tests/"))
        self.assertEqual(chain["relations"], ["calls", "calls"])
        self.assertEqual(chain["reference_lines"], [3, 3])
        self.assertEqual(chain["evidence"], "static")
        self.assertFalse(chain["direct"])
        self.assertIn("tests/test_api.py", result["review_files"])
        self.assertIn("tests/test_api.py", [t["path"] for t in result["test_candidates"]])
        with self.assertRaises(ValueError):
            graph.changes("", expected_revision="other")

    def test_ambiguous_and_missing(self):
        snap = Snapshot.from_files("r", "v", {**self.files, "second.py": "def parse(): pass"})
        result = snap.impact("parse")
        self.assertEqual(result["status"], "needs_clarification")
        self.assertEqual(len(result["candidates"]), 2)
        self.assertEqual(snap.impact("parse", path="lib.py")["seed_ids"], self.snap.impact("parse")["seed_ids"])
        self.assertEqual(snap.impact("par")["status"], "node_not_found")

    def test_unmatched_diff_not_safe(self):
        result = self.snap.changes("--- a/absent\n+++ b/absent\n@@ -1 +1 @@\n-a\n+b\n", expected_revision="base")
        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["changes"]["unmatched_paths"], ["absent"])

    def test_imports_are_not_execution_and_do_not_export_values(self):
        snap = Snapshot.from_files(
            "r",
            "v",
            {"a.py": "def f(key='private-data'):\n    raise RuntimeError(key)\n", "b.ini": "key=private-data\n"},
        )
        self.assertNotIn("private-data", json.dumps(snap.as_dict()))
        exposed = snap.impact("f")
        exposed["nodes"][0]["path"] = "elsewhere"
        self.assertEqual(snap.impact("f")["nodes"][0]["path"], "a.py")

    def test_reject_invalid_graph(self):
        for nodes, edges in [
            ([file("a"), file("a")], []),
            ([file("a")], [edge("a", "b")]),
            ([file("../a")], []),
            ([{**file("a"), "revision": "another"}], []),
            ([{**file("a"), "is_stale": True}], []),
        ]:
            with self.assertRaises(ValueError):
                Snapshot("r", "v", nodes, edges)

    def test_multiline_script_import(self):
        snap = Snapshot.from_files(
            "r",
            "v",
            {
                "a.ts": "export function value() { return 1; }",
                "b.ts": "import {value} from './a';\nexport function run() {\n  return value();\n}",
            },
        )
        paths = snap.impact("value")["paths"]
        self.assertTrue(
            any(p["path"] == "b.ts" and p["relations"] == ["calls"] and p["reference_lines"] == [3] for p in paths)
        )

    def test_deployment_suffix_requires_unique_match(self):
        files = {"env/settings.ini": "load=/srv/conf/app.json\n", "conf/app.json": "{}"}
        graph = Snapshot.from_files("r", "v", files)
        item = graph.impact(path="conf/app.json")["paths"][0]
        self.assertEqual(item["evidence"], "candidate")
        self.assertEqual(item["reference_lines"], [1])
        ambiguous = Snapshot.from_files("r", "v", {**files, "other/conf/app.json": "{}"})
        self.assertEqual(ambiguous.impact(path="conf/app.json")["paths"], [])
        self.assertEqual(ambiguous.impact(path="conf/app.json")["status"], "partial")

    def test_workspace_needs_explicit_checked_links(self):
        a = Snapshot("a", "one", [file("api")], [])
        b = Snapshot("b", "two", [file("api"), file("test_api.py")], [edge("test_api.py", "api")])
        target, caller = Ref("a", "one", "api"), Ref("b", "two", "api")
        self.assertFalse(Workspace([a, b], []).impact(target)["paths"])
        joined = Workspace([a, b], [Link(caller, target, "consumes", "api", 2)])
        result = joined.impact(target)
        self.assertEqual(result["paths"][-1]["repository"], "b")
        self.assertEqual(result["paths"][-1]["relations"], ["consumes", "calls"])
        self.assertEqual(result["test_candidates"][0]["revision"], "two")
        for link in [
            Link(Ref("b", "old", "api"), target, "consumes", "api", 2),
            Link(caller, target, "consumes", "api", 7),
        ]:
            with self.assertRaises(ValueError):
                Workspace([a, b], [link])


class WalkTests(unittest.TestCase):
    def test_limits_do_not_leak_dangling_edges(self):
        nodes = {k: file(k) for k in "abcd"}
        edges = [edge("b", "a"), edge("c", "b"), edge("a", "c"), edge("d", "b")]
        self.assertEqual(explore(nodes, edges, ["a"], depth=1)["limits_reached"], ["depth_limit"])
        result = explore(nodes, edges, ["a"], max_nodes=3)
        self.assertEqual(result["limits_reached"], ["node_limit"])
        self.assertTrue(
            all(
                e["source_node_id"] in result["visited"] and e["target_node_id"] in result["visited"]
                for e in result["edges"]
            )
        )
        self.assertEqual(explore(nodes, edges, ["a"]), explore(nodes, reversed(edges), ["a"]))
        with self.assertRaises(ValueError):
            explore(nodes, edges, ["a", "missing"], max_nodes=1)

    def test_evidence_beats_containment_and_inference(self):
        nodes = {key: file(key) for key in ("a", "b")}
        weak = {**edge("b", "a", "calls"), "id": "weak", "confidence": "INFERRED"}
        structure = {**edge("b", "a", "contains"), "id": "structure"}
        result = explore(nodes, [weak, structure, edge("b", "a", "references")], ["a"])
        self.assertEqual(result["paths"][0]["relations"], ["references"])
        self.assertEqual(result["paths"][0]["evidence"], "static")

    def test_java_names_do_not_conflate_production_and_tests(self):
        keys = ["Latest.java", "Contest.java", "HandlerTests.java", "HandlerTest.java"]
        graph = Snapshot("java", "r", [file(k) for k in keys], [edge(k, keys[0]) for k in keys[1:]])
        self.assertEqual({c["path"] for c in graph.impact(path=keys[0])["test_candidates"]}, set(keys[2:]))

    def test_sql_page_and_multiple_seeds(self):
        walk = Walk(["a", "b"], max_nodes=1)
        walk.advance([], more=True)
        self.assertEqual(walk.reasons, {"seed_limit", "edge_limit"})


class InvalidInputTests(unittest.TestCase):
    def test_reject_malformed_snapshot(self):
        data = Snapshot("repo", "rev", [file("a"), file("b")], [edge("a", "b")]).as_dict()
        for changes in (
            {"schema": True},
            {"warnings": "stale"},
            {"nodes": {}},
            {"edges": None},
            {"edges": [dict(edge("a", "b"), line=False)]},
            {"edges": [dict(edge("a", "b"), line=-1)]},
            {"edges": [dict(edge("a", "b"), is_current=0)]},
            {"nodes": [file("C:/absolute")], "edges": []},
            {"nodes": [file("a\x00b")], "edges": []},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                Snapshot.from_dict(data | changes)

    def test_integer_limits_only(self):
        graph = Snapshot("repo", "rev", [file("a")], [])
        for invalid in (True, 1.5, "2"):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                graph.impact(path="a", max_nodes=invalid)
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                Walk(["a"], depth=invalid)


class FileImpactTests(unittest.TestCase):
    def test_file_impact_includes_calls_without_import(self):
        symbol = dict(file("lib.py"), id="fn", node_type="function")
        graph = Snapshot("repo", "rev", [file("lib.py"), symbol, file("caller.py")], [edge("caller.py", "fn")])
        report = graph.impact(path="lib.py")
        self.assertEqual(report["review_files"], ["caller.py"])
        self.assertEqual(report["paths"][0]["node_ids"], ["fn", "caller.py"])
        self.assertEqual(graph.impact(path="lib.py", max_nodes=1)["seed_ids"], ["lib.py"])
        self.assertIn("seed_limit", graph.impact(path="lib.py", max_nodes=1)["limits_reached"])

    def test_schema_file_includes_table_and_view_consumers_but_not_column_mentions(self):
        schema = file("schema.sql")
        declarations = [dict(schema, id=kind, node_type=kind) for kind in ("table", "view", "column")]
        graph = Snapshot("repo", "rev", [schema, *declarations, file("index.sql"), file("query.sql")],
                         [edge("index.sql", "table", "indexes"), edge("query.sql", "view", "references")])
        report = graph.impact(path="schema.sql")
        self.assertEqual(set(report["seed_ids"]), {"schema.sql", "table", "view"})
        self.assertEqual(set(report["review_files"]), {"index.sql", "query.sql"})
        self.assertIn("seed_limit", graph.impact(path="schema.sql", max_nodes=2)["limits_reached"])

    def test_many_declarations_leave_room_for_dependents_in_other_files(self):
        schema = file("schema.sql")
        tables = [dict(schema, id=f"t{index:03}", node_type="table") for index in range(110)]
        graph = Snapshot("repo", "rev", [schema, *tables, file("install.sql"), file("index.sql")],
                         [edge("install.sql", "schema.sql", "references"), edge("index.sql", "t109", "indexes")])
        report = graph.impact(path="schema.sql")
        self.assertEqual(set(report["review_files"]), {"install.sql", "index.sql"})
        self.assertEqual((report["status"], report["limits_reached"]), ("truncated", ["seed_limit"]))
        self.assertLessEqual(len(report["nodes"]), 100)

    def test_bounded_walk_prefers_external_dependency_to_another_in_the_same_file(self):
        nodes = [file("a.sql"), file("z.sql"), dict(file("a.sql"), id="table", node_type="table")]
        edges = [edge("a.sql", "table", "indexes"), edge("z.sql", "table", "indexes")]
        for order in (edges, edges[::-1]):
            graph = Snapshot("repo", "rev", nodes, order)
            result = graph.impact(node_id="table", max_nodes=2)
            self.assertEqual(result["review_files"], ["z.sql"])
            self.assertIn("node_limit", result["limits_reached"])
