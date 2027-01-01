"""Check evidence and omissions against the portable SDK boundary."""

import unittest

from octryx_code_intelligence import Snapshot


class ImportCoverageTests(unittest.TestCase):
    def test_submodule_and_second_module_reach_consumer(self):
        for statement in ("from pkg import core", "import pkg, pkg.core", "from . import core as c"):
            path = "pkg/use.py" if "from ." in statement else "use.py"
            graph = Snapshot.from_files("r", "v", {"pkg/__init__.py": "", "pkg/core.py": "N=1", path: statement})
            report = graph.impact(path="pkg/core.py")
            self.assertIn(path, report["review_files"], statement)
            self.assertEqual(report["paths"][0]["reference_lines"], [1])

    def test_literal_loads_are_candidates_only(self):
        for source, consumer, target in [
            ("import importlib as lib\nplugin = lib.import_module('pkg.core')", "ui.py", "pkg/core.py"),
            ("from importlib import import_module as load\nload('pkg.core')", "ui.py", "pkg/core.py"),
            ("\n__import__('pkg.core')", "ui.py", "pkg/core.py"),
            ("\nconst lazy = () => import('./core')", "ui.ts", "core.ts"),
        ]:
            graph = Snapshot.from_files("r", "v", {consumer: source, target: ""})
            report = graph.impact(path=target)
            self.assertIn(consumer, report["review_files"], source)
            self.assertEqual(report["paths"][0]["reference_lines"], [2])
            self.assertEqual(report["paths"][0]["evidence"], "candidate")

    def test_ignored_text_and_ambiguous_paths(self):
        for source in (
            "// require('./core')",
            "const help = \"import('./core')\"",
            "/* import x from './core' */",
            "import('./core')",
            "require('./core' + suffix)",
        ):
            graph = Snapshot.from_files("r", "v", {"ui.ts": source, "core.ts": "", "core.js": ""})
            self.assertFalse(graph.impact(path="core.ts")["review_files"])
        graph = Snapshot.from_files("r", "v", {"ui.ts": "// require('./core')", "core.ts": ""})
        self.assertFalse(graph.impact(path="core.ts")["review_files"])

    def test_computed_dispatch_exposes_incomplete_coverage(self):
        for expr in ("actions[key]()", "def dispatch(key): actions[key]()", "module = __import__(name)"):
            graph = Snapshot.from_files("r", "v", {"a.py": f"def handler(): pass\nactions = {{'a':handler}}\n{expr}"})
            report = graph.impact("handler")
            self.assertEqual(report["status"], "partial", expr)
            self.assertFalse(report["review_files"])


class SourceRootImportTests(unittest.TestCase):
    def test_absolute_imports_reach_constants_under_source_roots(self):
        for root, package in (("src", "pkg"), ("backend", "app")):
            with self.subTest(root=root):
                use, target = f"{root}/{package}/use.py", f"{root}/{package}/core.py"
                files = {
                    f"{root}/{package}/__init__.py": "",
                    target: "LIMIT = 1\n",
                    use: f"from {package}.core import LIMIT\n",
                    f"other/{package}/core.py": "LIMIT = 2\n",
                }
                graph = Snapshot.from_files("r", "v", files)
                self.assertIn(use, graph.impact(path=target)["review_files"])
                self.assertFalse(graph.impact(path=f"other/{package}/core.py")["review_files"])

    def test_absolute_imports_do_not_guess_bare_stems_or_ambiguous_source_roots(self):
        for target, paths in (
            ("core", ["other/core.py"]),
            ("core", ["src/pkg/__init__.py", "src/pkg/core.py"]),
            ("pkg.core", ["one/src/pkg/core.py", "two/src/pkg/core.py"]),
            ("json", ["src/json.py"]),
        ):
            with self.subTest(target=target, paths=paths):
                graph = Snapshot.from_files(
                    "r", "v", {**dict.fromkeys(paths, ""), "src/pkg/use.py": f"import {target}"}
                )
                for path in paths:
                    self.assertFalse(graph.impact(path=path)["review_files"])

    def test_java_declared_types_own_imports_including_static_members(self):
        for statement in (
            "import lib.api.Limits;",
            "import static lib.api.Limits.MAX;",
            "import static lib.api.Limits.*;",
        ):
            with self.subTest(statement=statement):
                owner = "src/main/java/lib/api/Limits.java"
                files = {
                    owner: "package lib.api; public final class Limits { public static final int MAX = 3; }",
                    "lib/api/Limits.java": "package other; class Limits {}",
                    "client/Use.java": f"package client;\n{statement}\nclass Use {{}}",
                }
                graph = Snapshot.from_files("r", "v", files)
                report = graph.impact(path=owner)
                self.assertIn("client/Use.java", report["review_files"])
                self.assertEqual(report["paths"][0]["reference_lines"], [2])
                self.assertFalse(graph.impact(path="lib/api/Limits.java")["review_files"])

    def test_java_imports_respect_multiline_declarations_and_masked_text(self):
        files = {
            "lib/Config.java": "package lib; public record Config(int n) {}",
            "client/A.java": "package client; import /* type */ lib.\nConfig; class A {}",
            "client/B.java": 'package client; /* import lib.Config; */ class B { String x = "import lib.Config;"; }',
            "lib/Other.java": "package lib; class Other { class Config {} }",
        }
        graph = Snapshot.from_files("r", "v", files)
        self.assertEqual(graph.impact(path="lib/Config.java")["review_files"], ["client/A.java"])

    def test_java_wildcards_and_duplicate_declared_types_are_explicitly_uncertain(self):
        for statement in ("import lib.*;", "import lib.Value;", "import static unknown.Type.*;"):
            with self.subTest(statement=statement):
                files = {
                    "one/Value.java": "package lib; class Value {}",
                    "two/Value.java": "package lib; class Value {}",
                    "Use.java": statement + "\nclass Use {}",
                }
                graph = Snapshot.from_files("r", "v", files)
                result = graph.impact(path="one/Value.java")
                self.assertFalse(result["review_files"])
                self.assertEqual(result["status"], "partial")
                self.assertIn("1 unresolved imports or calls", graph.as_dict()["warnings"])


class PackageBoundaryTests(unittest.TestCase):
    def test_package_specifiers_are_not_repository_paths(self):
        for specifier in ("core", "vendor/core", "vendor.core"):
            target = specifier.replace(".", "/") + ".ts"
            graph = Snapshot.from_files("r", "v", {"ui.ts": f"import '{specifier}';", target: ""})
            self.assertFalse(graph.impact(path=target)["review_files"], specifier)
            self.assertEqual(graph.impact(path=target)["status"], "partial")
