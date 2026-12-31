"""The file map holds real dependencies only, in the direction source depends on target."""

import json
import unittest

from octryx_code_intelligence import Link, Ref, Snapshot, Workspace


def node(key, path, **fields):
    return {"id": key, "node_type": "function", "path": path, "line_start": 1, "line_end": 9, **fields}


def edge(source, target, relation="calls", confidence="EXTRACTED"):
    return {
        "id": f"{source}:{target}:{relation}",
        "source_node_id": source,
        "target_node_id": target,
        "relation": relation,
        "confidence": confidence,
        "line": 2,
    }


def links(graph):
    paths = {row["id"]: (row["repository"], row["path"]) for row in graph["files"]}
    return {
        (paths[row["source"]], paths[row["target"]]): (row["count"], row["verified"], row["relations"])
        for row in graph["links"]
    }


class ArchitectureTests(unittest.TestCase):
    def test_edges_between_two_files_become_one_directed_link(self):
        nodes = [node("a1", "a.py"), node("a2", "a.py"), node("b", "b.py"), node("alone", "alone.py")]
        edges = [edge("a1", "b"), edge("a2", "b"), edge("a1", "b", "imports"), edge("b", "a1"), edge("a1", "a2")]
        graph = Workspace([Snapshot("r", "v", nodes, edges)], []).architecture()
        self.assertEqual([row["path"] for row in graph["files"]], ["a.py", "alone.py", "b.py"])
        a, b = ("r", "a.py"), ("r", "b.py")
        self.assertEqual(links(graph), {(a, b): (3, True, ["calls", "imports"]), (b, a): (1, True, ["calls"])})
        self.assertEqual(graph["warning_count"], 0)

        reordered = Workspace([Snapshot("r", "v", nodes[::-1], edges[::-1])], []).architecture()
        self.assertEqual(json.dumps(reordered), json.dumps(graph))

    def test_structure_and_test_associations_are_not_dependencies(self):
        nodes = [node("a", "a.py"), node("b", "b.py")]
        edges = [edge("a", "b", relation) for relation in ("defines", "contains", "tested_by")]
        graph = Workspace([Snapshot("r", "v", nodes, edges)], []).architecture()
        self.assertEqual((len(graph["files"]), graph["links"]), (2, []))

    def test_one_uncertain_edge_leaves_the_link_unverified(self):
        nodes = [node("a", "a.py"), node("b", "b.py")]
        for confidence in ("INFERRED", "AMBIGUOUS", "unknown", None):
            with self.subTest(confidence=confidence):
                edges = [edge("a", "b", "imports"), edge("a", "b", confidence=confidence)]
                graph = Workspace([Snapshot("r", "v", nodes, edges)], []).architecture()
                self.assertEqual(list(links(graph).values()), [(2, False, ["calls", "imports"])])

    def test_repositories_stay_distinct_and_a_declared_link_is_unverified(self):
        web = Snapshot("web", "one", [node("n", "main.py")], [], ["stale_graph"])
        api = Snapshot("api", "two", [node("n", "main.py")], [])
        link = Link(Ref("web", "one", "n"), Ref("api", "two", "n"), "consumes", "main.py", 2)
        graph = Workspace([web, api], [link]).architecture()
        self.assertEqual(
            [(row["repository"], row["revision"]) for row in graph["files"]], [("api", "two"), ("web", "one")]
        )
        self.assertEqual(len({row["id"] for row in graph["files"]}), 2)
        self.assertEqual(links(graph), {(("web", "main.py"), ("api", "main.py")): (1, False, ["consumes"])})
        self.assertEqual(graph["warning_count"], 1)

    def test_extracted_source_keeps_its_direction_and_never_its_text(self):
        files = {
            "lib.py": "def parse(key='private-data'):\n    return key\n",
            "api.py": "from lib import parse\ndef handle():\n    return parse()\n",
        }
        graph = Workspace([Snapshot.from_files("r", "v", files)], []).architecture()
        self.assertEqual(set(links(graph)), {(("r", "api.py"), ("r", "lib.py"))})
        self.assertNotIn("private-data", json.dumps(graph))


if __name__ == "__main__":
    unittest.main()
