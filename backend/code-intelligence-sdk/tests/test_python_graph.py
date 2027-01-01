"""Focused tests for the offline Python AST adapter."""

import json
import unittest

from octryx_code_intelligence.python_graph import python_graph


def _edges(files, relation="calls"):
    return {
        (edge["source_node_id"], edge["target_node_id"])
        for edge in python_graph(files)["edges"]
        if edge["relation"] == relation
    }


class PythonGraphTests(unittest.TestCase):
    def test_contract_nodes_and_same_module_call(self):
        source = "def helper():\n    pass\n\nclass Box:\n    async def run(self):\n        helper()\n"
        graph = python_graph({"pkg/a.py": source})
        self.assertEqual(
            [(n["id"], n["name"], n["node_type"], n["line_start"], n["line_end"]) for n in graph["nodes"]],
            [
                ("file:pkg/a.py", "a.py", "file", 1, 6),
                ("symbol:pkg/a.py:helper", "helper", "function", 1, 2),
                ("symbol:pkg/a.py:Box", "Box", "class", 4, 6),
                ("symbol:pkg/a.py:Box.run", "run", "method", 5, 6),
            ],
        )
        self.assertEqual({n["path"] for n in graph["nodes"]}, {"pkg/a.py"})
        (edge,) = graph["edges"]
        self.assertEqual(set(edge), {"id", "source_node_id", "target_node_id", "relation", "confidence", "line"})
        self.assertEqual(edge["source_node_id"], "symbol:pkg/a.py:Box.run")
        self.assertEqual(edge["target_node_id"], "symbol:pkg/a.py:helper")
        self.assertEqual((edge["relation"], edge["confidence"], edge["line"]), ("calls", "EXTRACTED", 6))

    def test_import_forms_resolve_to_the_same_definition(self):
        target = "symbol:src/pkg/core.py:work"
        for statement, call in (
            ("import pkg.core", "pkg.core.work()"),
            ("import pkg.core as c", "c.work()"),
            ("from pkg import core as c", "c.work()"),
            ("from pkg.core import work as w", "w()"),
            ("from . import core", "core.work()"),
            ("from .core import work", "work()"),
            ("from ..pkg.core import work", "work()"),
        ):
            with self.subTest(statement=statement):
                files = {
                    "src/pkg/__init__.py": "",
                    "src/pkg/core.py": "def work(): pass\n",
                    "src/pkg/use.py": f"{statement}\ndef go():\n    {call}\n",
                }
                self.assertEqual(_edges(files), {("symbol:src/pkg/use.py:go", target)})
                self.assertIn(("file:src/pkg/use.py", "file:src/pkg/core.py"), _edges(files, "imports"))

    def test_test_callers_and_package_reexports(self):
        files = {
            "app/__init__.py": "from .run import run\n",
            "app/run.py": "def run(): pass\n",
            "tests/test_run.py": "from app import run\ndef test_run():\n    assert run() is None\n",
        }
        self.assertEqual(_edges(files), {("symbol:tests/test_run.py:test_run", "symbol:app/run.py:run")})

    def test_self_calls_require_one_definition_in_the_class(self):
        files = {
            "a.py": (
                "class A(Base):\n"
                "    def one(self): self.two(); self.inherited(); self.patched()\n"
                "    def two(self): pass\n"
                "    def patched(self): self.patched = None\n"
                "    def rebound(self):\n        self = other\n        self.two()\n"
                "    @staticmethod\n    def static(value): value.two()\n"
            )
        }
        self.assertEqual(_edges(files), {("symbol:a.py:A.one", "symbol:a.py:A.two")})

    def test_uncertain_names_produce_no_edges(self):
        for source in (
            "def f(): pass\ndef f(): pass\nf()\n",
            "def f(): pass\ndef go(f): f()\n",
            "def f(): pass\ndef go():\n    f = make\n    f()\n",
            "def f(): pass\ndef swap():\n    global f\n    f = None\ndef go(): f()\n",
            "from unknown import *\ndef f(): pass\nf()\n",
            "try:\n    from fast import f\nexcept ImportError:\n    def f(): pass\nf()\n",
            "class A:\n    def f(self): pass\n    def go(self): f()\n",
            "class A:\n    def f(self): pass\ndef go(item): item.f()\n",
        ):
            with self.subTest(source=source):
                graph = python_graph({"a.py": source})
                self.assertEqual(graph["edges"], [])
                self.assertTrue(any("ambiguous call(s) omitted" in item for item in graph["warnings"]))

    def test_ambiguous_and_external_modules_are_not_guessed(self):
        ambiguous = {
            "one/pkg/__init__.py": "def f(): pass\n",
            "two/pkg/__init__.py": "def f(): pass\n",
            "main.py": "from pkg import f\nf()\n",
        }
        self.assertEqual(python_graph(ambiguous)["edges"], [])
        external = {"json.py": "def loads(): pass\n", "tools/vendor.py": "def f(): pass\n"}
        external["main.py"] = "import json\nimport vendor\njson.loads()\nvendor.f()\n"
        self.assertEqual(python_graph(external)["edges"], [])

    def test_import_cycles_terminate(self):
        files = {"a.py": "from b import f\nf()\n", "b.py": "from a import f\n"}
        self.assertEqual(_edges(files), set())
        self.assertEqual(len(_edges(files, "imports")), 2)

    def test_duplicate_symbols_have_unique_ids(self):
        source = "class A:\n    def f(self): pass\nclass A:\n    def f(self): pass\n"
        ids = [node["id"] for node in python_graph({"a.py": source})["nodes"]]
        self.assertEqual(len(ids), 5)
        self.assertEqual(len(set(ids)), 5)

    def test_no_execution_or_source_disclosure_on_valid_and_invalid_files(self):
        files = {
            "ok.py": "KEY = 'sentinel-value'  # sentinel-value\nraise SystemExit(KEY)\n",
            "bad.py": "KEY = 'sentinel-value\n",
            "nul.py": "KEY = 'sentinel-value'\0",
            "notes.txt": "sentinel-value",
        }
        graph = python_graph(files)
        self.assertNotIn("sentinel-value", json.dumps(graph))
        self.assertEqual({node["id"] for node in graph["nodes"]}, {f"file:{path}" for path in files})
        self.assertEqual(sum("could not be parsed" in item for item in graph["warnings"]), 2)

    def test_output_is_independent_of_input_order(self):
        files = {"b.py": "from a import f\nf()\n", "a.py": "def f(): pass\n"}
        self.assertEqual(python_graph(files), python_graph(dict(reversed(files.items()))))
        self.assertEqual(python_graph({})["nodes"], [])


if __name__ == "__main__":
    unittest.main()
