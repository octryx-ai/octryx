"""Module structure and the public functions that hosts build on."""

import ast
import importlib
import unittest
from graphlib import CycleError, TopologicalSorter
from pathlib import Path

import octryx_code_intelligence as package
from octryx_code_intelligence import history
from octryx_code_intelligence.native import extract, outline, outline_java

ROOT = Path(package.__file__).parent
MAX_LINES = 300


def module_name(path: Path) -> str:
    parts = path.relative_to(ROOT.parent).with_suffix("").parts
    return ".".join(parts[:-1] if parts[-1] == "__init__" else parts)


def package_imports(path: Path, modules: set[str]) -> set[str]:
    """Return every imported package module, including imports inside functions."""
    parent = path.relative_to(ROOT.parent).parent.parts
    found = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            anchor = parent[: len(parent) - node.level + 1] if node.level else ()
            base = ".".join([*anchor, *([node.module] if node.module else [])])
            children = {f"{base}.{alias.name}" for alias in node.names} & modules
            found.update(children or {base})
    return found & modules


class StructureTests(unittest.TestCase):
    def test_modules_stay_small(self):
        sizes = {str(path.relative_to(ROOT)): len(path.read_text(encoding="utf-8").splitlines())
                 for path in ROOT.rglob("*.py")}  # fmt: skip
        self.assertEqual({path: size for path, size in sizes.items() if size > MAX_LINES}, {})

    def test_modules_have_no_import_cycles(self):
        paths = {module_name(path): path for path in ROOT.rglob("*.py")}
        graph = {name: package_imports(path, set(paths)) for name, path in paths.items()}
        try:
            TopologicalSorter(graph).prepare()
        except CycleError as error:
            self.fail(f"import cycle: {error.args[1]}")


class PublicFunctionTests(unittest.TestCase):
    def test_issue_references(self):
        self.assertEqual(history.issue_references("ABC-12 fixes #7, not UTF-8"), ["ABC-12", "#7"])

    def test_file_node(self):
        node = extract.file_node(relative_path="a.yaml", language="resource", text="a: 1\nb: 2", item={})
        self.assertEqual((node["kind"], node["path"], node["line_count"]), ("file", "a.yaml", 2))

    def test_outlines(self):
        python = outline.python_outline(Path("a.py"), "class A:\n    def run(self): pass\n")
        self.assertEqual([(row["name"], row["parents"]) for row in python], [("A", []), ("run", ["A"])])
        java = outline_java.java_outline(Path("A.java"), "public class A {\n}\n")
        self.assertEqual([(row["name"], row["kind"]) for row in java], [("A", "class")])

    def test_established_import_paths_remain(self):
        limits = (
            "MAX_FILES MAX_FILE_CHARS MAX_SQL_CHARS MAX_TOTAL_CHARS MAX_EDGES MAX_WARNINGS MAX_DEPTH MAX_VALUE_CHARS"
        )
        expected = {
            "resources": f"resource_graph {limits}",
            "entities": "resource_entities MAX_ENTITIES MAX_KEY_CHARS",
            "changes": "resolve_changes MAX_DIFF_CHARS MAX_FILES MAX_NODES MAX_SEED_NODES MAX_WARNINGS",
            "sql_ddl": "Column ForeignKey Identifier Index Name Relation read_ddl "
            "MAX_STATEMENT_TOKENS MAX_IDENTIFIER_CHARS MAX_NAME_PARTS",
            "python_graph": "python_graph LIMITATIONS",
            "snapshot": "Link Ref Snapshot Workspace",
            "cli": "main InputError MAX_FILES MAX_FILE_BYTES MAX_TOTAL_BYTES MAX_LISTING_BYTES MAX_DIFF_BYTES "
            "MAX_SNAPSHOT_BYTES MAX_PATH_CHARS GIT_TIMEOUT_SECONDS",
            "native.graph_language_extractors": "NativeLanguageExtractor extract_calls extract_routes extract_symbols "
            "get_native_language_extractor list_native_language_extractors",
        }
        for name, members in expected.items():
            module = importlib.import_module(f"octryx_code_intelligence.{name}")
            with self.subTest(module=name):
                self.assertEqual([member for member in members.split() if not hasattr(module, member)], [])


if __name__ == "__main__":
    unittest.main()
