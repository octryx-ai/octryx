"""One graph assembly serves hosts and snapshots, with a fixed row order and truthful parser names."""

import importlib
import unittest
from pathlib import Path
from unittest.mock import patch

from octryx_code_intelligence import Snapshot
from octryx_code_intelligence.native import outline_java

SOURCES = {
    "src/api.py": "from src.lib import parse\n\ndef handle():\n    return parse()\n",
    "src/lib.py": "def parse():\n    return 1\n",
}
RESOURCES = {
    "conf/base.ini": "[main]\nenabled=sentinel\n",
    "env/app.properties": "config=/opt/conf/base.ini\n",
}
JAVA = "package demo;\npublic class A {\n  public String run() { return null; }\n}\n"


def code_graph(sources, resources):
    assembly = importlib.import_module("octryx_code_intelligence.graph_assembly")
    return assembly.code_graph(
        [{"path": path, "language": "python"} for path in sources],
        sources,
        [{"path": path, "size_bytes": len(text)} for path, text in resources.items()],
        resources,
    )


class CodeGraphTests(unittest.TestCase):
    def test_rows_are_ordered_code_then_files_then_declarations(self):
        graph = code_graph(SOURCES, RESOURCES)
        self.assertEqual(
            [(row["kind"], row["path"], row["label"]) for row in graph["nodes"]],
            [
                ("file", "src/api.py", "src/api.py"),
                ("function", "src/api.py", "handle"),
                ("file", "src/lib.py", "src/lib.py"),
                ("function", "src/lib.py", "parse"),
                ("file", "conf/base.ini", "conf/base.ini"),
                ("file", "env/app.properties", "env/app.properties"),
                ("config_key", "conf/base.ini", "enabled"),
                ("config_key", "env/app.properties", "config"),
            ],
        )
        kinds = [row["kind"] for row in graph["edges"]]
        self.assertEqual(kinds[:-2], ["defines", "defines", "imports", "calls", "runtime_reference"])
        self.assertEqual(kinds[-2:], ["defines", "defines"])

    def test_resource_rows_keep_the_host_contract(self):
        graph = code_graph({}, RESOURCES)
        declaration = next(row for row in graph["nodes"] if row["label"] == "enabled")
        self.assertEqual(
            {key: value for key, value in declaration.items() if key != "id"},
            {
                "label": "enabled",
                "kind": "config_key",
                "path": "conf/base.ini",
                "language": "resource",
                "line_start": 2,
                "line_end": 2,
                "qualified_name": "main.enabled",
                "metadata": {},
            },
        )
        self.assertEqual(
            graph["edges"][0],
            {
                "source": "file:env/app.properties",
                "target": "file:conf/base.ini",
                "kind": "runtime_reference",
                "confidence": "INFERRED",
                "metadata": {"line": 1, "extractor": "configuration"},
            },
        )
        self.assertNotIn("sentinel", str(graph))

    def test_host_and_snapshot_graphs_have_the_same_identities(self):
        graph = code_graph(SOURCES, RESOURCES)
        snapshot = Snapshot.from_files("repo", "rev", {**SOURCES, **RESOURCES}).as_dict()
        self.assertEqual({row["id"] for row in graph["nodes"]}, {row["id"] for row in snapshot["nodes"]})
        self.assertEqual(
            {(row["source"], row["target"], row["kind"], row["confidence"]) for row in graph["edges"]},
            {
                (row["source_node_id"], row["target_node_id"], row["relation"], row["confidence"])
                for row in snapshot["edges"]
            },
        )


class ParserNameTests(unittest.TestCase):
    def test_a_missing_parser_is_not_reported_as_tree_sitter(self):
        with patch.object(outline_java, "TreeSitterParser", None):
            rows = outline_java.java_outline(Path("A.java"), JAVA)
        self.assertEqual([(row["name"], row["backend"]) for row in rows], [("A", "java_regex"), ("run", "java_regex")])

    def test_a_failing_parser_is_not_reported_as_tree_sitter(self):
        with (
            patch.object(outline_java, "TreeSitterLanguage", side_effect=ValueError),
            patch.object(outline_java, "TreeSitterParser", object()),
            patch.object(outline_java, "tree_sitter_java", create=True),
        ):
            rows = outline_java.java_outline(Path("A.java"), JAVA)
        self.assertEqual({row["backend"] for row in rows}, {"java_regex"})


if __name__ == "__main__":
    unittest.main()
