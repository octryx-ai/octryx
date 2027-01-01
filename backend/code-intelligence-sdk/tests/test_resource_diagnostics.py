"""Resource diagnostics stay complete when warnings or edges reach their limits."""

import unittest
from unittest.mock import patch

from octryx_code_intelligence import deployment, graph_assembly, resources
from octryx_code_intelligence.deployment import configuration_graph, configuration_report
from octryx_code_intelligence.diagnostics import Diagnostics, cap_warnings
from octryx_code_intelligence.graph_assembly import code_graph
from octryx_code_intelligence.helm import helm_graph
from octryx_code_intelligence.resources import MAX_WARNINGS, resource_graph
from octryx_code_intelligence.static_paths import MAX_VALUE

OMITTED = "warning limit reached; further warnings omitted"
MULTIPLE_SOURCES = (
    "apiVersion: argoproj.io/v1alpha1\nkind: Application\n"
    "metadata:\n  name: a\nspec:\n  sources:\n  - path: deploy/app\n"
)


def graph_of(texts, sources=None):
    sources = sources or {}
    return code_graph(
        [{"path": path, "language": "python"} for path in sources],
        sources,
        [{"path": path, "size_bytes": len(text)} for path, text in texts.items()],
        texts,
    )


def diagnostics(sql=0, runtime=0, warnings=0, truncated=False, incomplete=False):
    return {
        "unresolved_sql_count": sql,
        "unresolved_runtime_count": runtime,
        "warning_count": warnings,
        "warnings_truncated": truncated,
        "scan_incomplete": incomplete,
    }


def limited(files, **limits):
    with patch.multiple(resources, **limits), patch.multiple(deployment, **limits):
        return configuration_report(files)[1]


def indexes(count):
    return "".join(f"CREATE INDEX i{number} ON missing (id);\n" for number in range(count))


class ResourceDiagnosticsTests(unittest.TestCase):
    def test_resolved_resources_report_zero(self):
        graph = graph_of({"conf/run.ini": "[main]\nenabled=1\n", "env/a.properties": "load=/opt/conf/run.ini\n"})
        self.assertEqual(graph["resource_diagnostics"], diagnostics())
        self.assertEqual(graph["warnings"], [])

    def test_sql_sites_are_unique_by_path_and_line(self):
        pair = "CREATE INDEX a ON missing (id); CREATE INDEX b ON missing (id);\n"
        graph = graph_of({"a.sql": pair + "CREATE INDEX c ON missing (id);\n", "b.sql": pair})
        self.assertEqual(graph["resource_diagnostics"], diagnostics(sql=3, warnings=3))

    def test_missing_and_ambiguous_runtime_paths_are_counted(self):
        files = {
            "env/a.properties": "one=/opt/conf/none.ini\ntwo=/opt/conf/run.ini\n",
            "x/conf/run.ini": "",
            "y/conf/run.ini": "",
        }
        # Both sites share one summary message.
        self.assertEqual(graph_of(files)["resource_diagnostics"], diagnostics(runtime=2, warnings=1))

    def test_code_references_stay_separate(self):
        sources = {"a.py": "def run():\n    return missing()\n"}
        alone = graph_of({}, sources)
        combined = graph_of({"a.sql": indexes(1)}, sources)
        self.assertTrue(alone["unresolved_references"])
        self.assertEqual(combined["unresolved_references"], alone["unresolved_references"])
        self.assertEqual(combined["resource_diagnostics"], diagnostics(sql=1, warnings=1))


class LimitTests(unittest.TestCase):
    def test_exactly_the_warning_limit_is_not_truncated(self):
        graph = graph_of({"a.sql": indexes(MAX_WARNINGS)})
        self.assertEqual(graph["resource_diagnostics"], diagnostics(sql=MAX_WARNINGS, warnings=MAX_WARNINGS))
        self.assertEqual(len(graph["warnings"]), MAX_WARNINGS)
        self.assertNotIn(OMITTED, graph["warnings"])

    def test_sql_counts_survive_the_warning_limit(self):
        count = MAX_WARNINGS + 50
        graph = graph_of({"a.sql": indexes(count)})
        self.assertEqual(graph["resource_diagnostics"], diagnostics(sql=count, warnings=count, truncated=True))
        self.assertEqual(len(graph["warnings"]), MAX_WARNINGS)
        self.assertIn(OMITTED, graph["warnings"])

    def test_nested_producers_are_counted_before_their_own_limits(self):
        count = MAX_WARNINGS + 5
        includes = "".join(f"\\i missing{number}.sql\n" for number in range(count))
        applications = {f"apps/{number}.yaml": MULTIPLE_SOURCES for number in range(count)}
        for name, files in (("resources", {"a.sql": includes}), ("helm", applications)):
            with self.subTest(producer=name):
                graph = graph_of({**files, "env/a.properties": "one=/opt/conf/none.ini\n"})
                self.assertEqual(
                    graph["resource_diagnostics"], diagnostics(runtime=1, warnings=count + 1, truncated=True)
                )
                self.assertEqual(len(graph["warnings"]), MAX_WARNINGS)
                self.assertEqual(graph["warnings"][-1], OMITTED)

    def test_runtime_paths_after_the_edge_limit_are_counted(self):
        files = {
            "conf/a.ini": "",
            "conf/b.ini": "",
            "env/a.properties": "one=/opt/conf/a.ini\ntwo=/opt/conf/b.ini\nthree=/opt/conf/none.ini\n",
        }
        with patch.object(deployment, "MAX_EDGES", 1):
            graph = graph_of(files)
        self.assertEqual(sum(row["kind"] == "runtime_reference" for row in graph["edges"]), 1)
        self.assertEqual(graph["resource_diagnostics"], diagnostics(runtime=1, warnings=2))

    def test_the_newest_warning_can_be_kept(self):
        self.assertEqual(cap_warnings(["a", "b", "c", "d"], 3), ["a", "b", OMITTED])
        self.assertEqual(cap_warnings(["a", "b", "c", "d"], 3, keep_last=True), ["a", OMITTED, "d"])


class IncompleteScanTests(unittest.TestCase):
    def test_limits_that_omit_input_do_not_report_a_verified_zero(self):
        files = {"env/a.properties": "one=/opt/conf/none.ini\n"}
        self.assertEqual(configuration_report(files)[1], Diagnostics(1, 1, False, False))
        cases = (
            ("file count", {"a.txt": "", **files}, {"MAX_FILES": 1}),
            ("file size", files, {"MAX_FILE_CHARS": 10}),
            ("total size", files, {"MAX_TOTAL_CHARS": 10}),
        )
        for name, supplied, limits in cases:
            with self.subTest(limit=name):
                self.assertEqual(limited(supplied, **limits), Diagnostics(0, 1, False, True))

    def test_a_reference_scan_stopped_by_the_edge_limit_is_incomplete(self):
        files = {"a.sql": "\\i b.sql\n", "b.sql": ""}
        self.assertFalse(configuration_report(files)[1].incomplete)
        self.assertTrue(limited(files, MAX_EDGES=0).incomplete)

    def test_skipped_paths_and_unreadable_content_are_incomplete(self):
        cases = (
            ("invalid path", {"../a.properties": "one=/opt/conf/none.ini\n"}),
            ("not text", {"env/a.properties": None}),
            ("malformed", {"a.yaml": "a: [1, 2\n"}),
        )
        for name, files in cases:
            with self.subTest(input=name):
                self.assertTrue(configuration_report(files)[1].incomplete)

    def test_only_oversized_values_that_may_be_paths_are_incomplete(self):
        path = "/opt/" + "a" * MAX_VALUE + "/none.ini"
        cases = (("path", path, True), ("quoted", f'"{path}"', True), ("prose", "word, " * MAX_VALUE, False))
        for name, value, expected in cases:
            with self.subTest(value=name):
                report = configuration_report({"env/a.properties": f"one={value}\n"})[1]
                self.assertEqual((report.unresolved, report.incomplete), (0, expected))

    def test_sql_above_the_general_file_limit_matters_only_in_a_chart_template(self):
        text = "SELECT 1 FROM t;\n"
        self.assertFalse(limited({"a.sql": text}, MAX_FILE_CHARS=10).incomplete)
        chart = {"Chart.yaml": "name: x", "templates/a.sql": text}
        self.assertTrue(limited(chart, MAX_FILE_CHARS=10).incomplete)

    def test_either_producer_marks_the_graph_incomplete(self):
        rows = {"nodes": [], "edges": [], "warnings": []}
        report = (rows, Diagnostics(0, 0, False, incomplete=True))
        for producer in ("configuration_report", "entity_report"):
            with self.subTest(producer=producer), patch.object(graph_assembly, producer, return_value=report):
                self.assertEqual(graph_of({})["resource_diagnostics"], diagnostics(incomplete=True))

    def test_public_graphs_keep_their_shape(self):
        self.assertEqual(set(resource_graph({})), {"nodes", "edges", "warnings"})
        self.assertEqual(set(configuration_graph({})), {"nodes", "edges", "warnings"})
        self.assertEqual(set(helm_graph({})), {"edges", "warnings"})


if __name__ == "__main__":
    unittest.main()
