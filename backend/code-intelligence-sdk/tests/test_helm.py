"""Focused tests for static Helm and Argo CD dependencies."""

import json
import unittest

from octryx_code_intelligence.helm import helm_graph
from octryx_code_intelligence.resources import resource_graph

CHART = "app/Chart.yaml"
VALUES = "app/values.yaml"
TEMPLATE = "app/templates/a.yaml"


def links(files):
    return {
        (
            edge["source_node_id"].removeprefix("file:"),
            edge["target_node_id"].removeprefix("file:"),
            edge["relation"],
            edge["line"],
            edge["confidence"],
        )
        for edge in helm_graph(files)["edges"]
    }


def chart(template, values="", metadata="name: app\nversion: 1.0.0\n"):
    return {CHART: metadata, VALUES: values, TEMPLATE: template}


def application(source, name="apps/a.yaml"):
    return {name: f"apiVersion: argoproj.io/v1alpha1\nkind: Application\nspec:\n{source}"}


class TemplateTests(unittest.TestCase):
    def assert_values(self, template, values, line):
        expected = set() if line is None else {(TEMPLATE, VALUES, "helm_values", line, "INFERRED")}
        self.assertEqual(links(chart(template, values)), expected, template)

    def test_result_shape_and_confidence(self):
        files = chart("a: {{ .Values.image.tag }}\nb: {{ .Chart.Name }}\n", "image:\n  tag: x\n")
        graph = helm_graph(files)
        self.assertEqual(set(graph), {"edges", "warnings"})
        self.assertEqual(graph["warnings"], [])
        for edge in graph["edges"]:
            self.assertEqual(set(edge), {"id", "source_node_id", "target_node_id", "relation", "confidence", "line"})
        self.assertEqual(
            links(files),
            {(TEMPLATE, VALUES, "helm_values", 1, "INFERRED"), (TEMPLATE, CHART, "helm_chart", 2, "EXTRACTED")},
        )
        self.assertEqual(graph, helm_graph(dict(reversed(files.items()))))
        self.assertEqual(helm_graph({}), {"edges": [], "warnings": []})

    def test_values_require_the_exact_default_key(self):
        values = (
            "# off: 1\nimage: &image # note\n  tag: ''\nempty:\ntext: |\n  hidden: 1\nitems:\n- entry: 1\n  other: 2\n"
            'flow: {inner: 1}\n"quoted": 1\nlast: 1\n---\nsecond: 1\n'
        )
        for key in ("image", "image.tag", "empty", "text", "items", "flow", "quoted", "last"):
            self.assert_values(f"{{{{ .Values.{key} }}}}", values, 1)
        for key in ("off", "tag", "image.ta", "text.hidden", "hidden", "items.entry", "items.other", "second"):
            self.assert_values(f"{{{{ .Values.{key} }}}}", values, None)

    def test_chart_fields_require_declared_metadata(self):
        self.assertEqual(links(chart("{{ .Chart.AppVersion }}{{ .Chart.Unknown }}{{ .Chart.name }}")), set())

    def test_comments_strings_plain_text_and_dynamic_lookups_are_ignored(self):
        for template in (
            "{{/* .Values.x }} {{ .Values.x */}}",
            "{{- /* .Values.x */ -}}",
            '{{ "}} .Values.x" }}',
            '{{ "\\" .Values.x" }}',
            "{{ `.Values.x` }}",
            "text .Values.x",
            '{{ index .Values "x" }}',
            "{{ .other.Values.x }}{{ $other.Values.x }}{{ (f).Values.x }}",
        ):
            self.assert_values(template, "x: 1\n", None)

    def test_multiline_actions_report_the_reference_line(self):
        self.assert_values('{{/*\n*/}}\n{{- printf "}}"\n  ($.Values.x) -}}', "x: 1\n", 4)

    def test_rebound_context(self):
        values = "x: 1\nlist: []\n"
        for template, line in (
            ("{{ range .other }}\n{{ .Values.x }}{{ end }}", None),
            ("{{ with .other }}\n{{ if .y }}{{ .Values.x }}{{ end }}{{ end }}", None),
            ("{{ range .other }}\n{{ $.Values.x }}{{ end }}", 2),
            ("{{ range .Values.list }}\n{{ end }}", 1),
            ("{{ with .other }}\n{{ else }}\n{{ .Values.x }}{{ end }}", 3),
            ("{{ with .other }}\n{{ else with .Values.x }}\n{{ .Values.x }}{{ end }}", 2),
            ("{{ with .other }}{{ end }}\n{{ .Values.x }}", 2),
        ):
            self.assert_values(template, values, line)

    def test_named_templates_are_inferred_and_direct_evidence_wins(self):
        helper = '{{ define "n" }}{{ .Chart.Name }}{{ end }}\n'
        self.assertEqual(links(chart(helper)), {(TEMPLATE, CHART, "helm_chart", 1, "INFERRED")})
        self.assertEqual(
            links(chart(helper + "{{ .Chart.Name }}\n{{ .Chart.Name }}")),
            {(TEMPLATE, CHART, "helm_chart", 2, "EXTRACTED")},
        )

    def test_library_templates_have_no_own_context(self):
        metadata = "name: app\ntype: library\n"
        self.assertEqual(links(chart("{{ .Chart.Name }}{{ .Values.x }}", "x: 1\n", metadata)), set())

    def test_subcharts_use_their_own_files(self):
        files = chart("{{ .Values.sub.x }}", "y: 1\n")
        source = "app/charts/sub/templates/b.tpl"
        files |= {
            "app/charts/sub/Chart.yaml": "name: sub\n",
            "app/charts/sub/values.yaml": "x: 1\n",
            source: "{{ .Values.y }}\n{{ .Values.x }}{{ .Chart.Name }}",
        }
        self.assertEqual(
            links(files),
            {
                (source, "app/charts/sub/values.yaml", "helm_values", 2, "INFERRED"),
                (source, "app/charts/sub/Chart.yaml", "helm_chart", 2, "EXTRACTED"),
            },
        )

    def test_root_chart_and_non_chart_templates(self):
        files = {"Chart.yaml": "name: a\n", "templates/NOTES.txt": "{{ .Chart.Name }}"}
        self.assertEqual(links(files), {("templates/NOTES.txt", "Chart.yaml", "helm_chart", 1, "EXTRACTED")})
        del files["Chart.yaml"]
        self.assertEqual(links(files | {"values.yaml": "x: 1\n", "templates/a.yaml": "{{ .Values.x }}"}), set())

    def test_malformed_templates_and_private_content(self):
        marker = "syntheticprivatemarker"
        files = chart(f"{{{{ .Values.{marker} }}}}\n{{{{ {marker}", f"{marker}: {marker}\n")
        graph = helm_graph(files)
        self.assertEqual(len(graph["edges"]), 1)
        self.assertEqual(graph["warnings"], [f"malformed template: {TEMPLATE}"])
        self.assertNotIn(marker, json.dumps(graph))
        deep = helm_graph(chart("{{ if .x }}" * 100))
        self.assertEqual(deep["warnings"], [f"nesting limit reached: {TEMPLATE}"])


class ArgoTests(unittest.TestCase):
    SOURCE = (
        "  source:\n    repoURL: https://example.com/private.git\n    path: deploy/app\n    helm:\n"
        "      valueFiles:\n      - values.yaml\n      - ../env/prod.yaml\n      - missing.yaml\n"
        "      - $ref/values.yaml\n      - https://example.com/values.yaml\n      - ../../../values.yaml\n"
    )
    CHART = {"deploy/app/Chart.yaml": "name: app\n", "deploy/app/values.yaml": "", "deploy/env/prod.yaml": ""}

    def test_unique_local_chart_and_value_files_are_inferred(self):
        files = self.CHART | application(self.SOURCE)
        graph = helm_graph(files)
        self.assertEqual(
            links(files),
            {
                ("apps/a.yaml", "deploy/app/Chart.yaml", "argocd_chart", 6, "INFERRED"),
                ("apps/a.yaml", "deploy/app/values.yaml", "argocd_values", 9, "INFERRED"),
                ("apps/a.yaml", "deploy/env/prod.yaml", "argocd_values", 10, "INFERRED"),
            },
        )
        self.assertEqual(graph["warnings"], [])
        self.assertNotIn("example.com", json.dumps(graph))

    def test_later_documents_keep_file_line_numbers(self):
        files = self.CHART | application("  source: {path: ./deploy/app}\n")
        files["apps/a.yaml"] = f"kind: Other\n---\n{files['apps/a.yaml']}"
        self.assertEqual(links(files), {("apps/a.yaml", "deploy/app/Chart.yaml", "argocd_chart", 6, "INFERRED")})

    def test_root_chart(self):
        files = {"Chart.yaml": "name: a\n"} | application("  source:\n    path: .\n")
        self.assertEqual(links(files), {("apps/a.yaml", "Chart.yaml", "argocd_chart", 5, "INFERRED")})

    def test_external_and_ambiguous_charts_are_not_guessed(self):
        self.assertEqual(helm_graph(application(self.SOURCE)), {"edges": [], "warnings": []})
        nested = {"vendor/deploy/app/Chart.yaml": "name: app\n"}
        self.assertEqual(helm_graph(nested | application(self.SOURCE)), {"edges": [], "warnings": []})
        self.assertEqual(
            helm_graph(self.CHART | nested | application(self.SOURCE)),
            {"edges": [], "warnings": ["ambiguous local chart: apps/a.yaml:6"]},
        )

    def test_only_single_source_applications_are_analyzed(self):
        text = application(self.SOURCE)["apps/a.yaml"]
        for changed in (
            text.replace("kind: Application", "kind: ApplicationSet"),
            text.replace("argoproj.io/v1alpha1", "example.com/v1 # argoproj.io/"),
            text.replace("apiVersion: ", "# apiVersion: "),
            text.replace("    path:", "    chart: app\n    path:"),
            text.replace("path: deploy/app", "path: '{{ path }}'"),
        ):
            self.assertEqual(helm_graph(self.CHART | {"apps/a.yaml": changed}), {"edges": [], "warnings": []})
        multiple = application("  sources:\n  - path: deploy/app\n")
        multiple["apps/a.yaml"] += f"---\n{multiple['apps/a.yaml']}"
        self.assertEqual(
            helm_graph(self.CHART | multiple),
            {"edges": [], "warnings": ["multiple Argo CD sources not analyzed: apps/a.yaml"]},
        )

    def test_edge_ids_do_not_collide_with_resource_references(self):
        files = self.CHART | application(self.SOURCE, "deploy/env/a.yaml")
        ids = [edge["id"] for graph in (helm_graph(files), resource_graph(files)) for edge in graph["edges"]]
        self.assertEqual(len(ids), len(set(ids)))


if __name__ == "__main__":
    unittest.main()
