"""Focused tests for deterministic file-level resource references."""

import json
import unittest
from unittest.mock import patch

from octryx_code_intelligence import resources
from octryx_code_intelligence.resources import resource_graph


def links(files):
    return {
        (
            edge["source_node_id"].removeprefix("file:"),
            edge["target_node_id"].removeprefix("file:"),
            edge["relation"],
            edge["line"],
        )
        for edge in resource_graph(files)["edges"]
    }


class ContractTests(unittest.TestCase):
    def test_result_shape(self):
        graph = resource_graph({"a.json": '{\n  "$ref": "b.json"\n}\n', "b.json": "{}"})
        self.assertEqual(set(graph), {"nodes", "edges", "warnings"})
        self.assertEqual(
            graph["nodes"][0],
            {
                "id": "file:a.json",
                "path": "a.json",
                "name": "a.json",
                "node_type": "file",
                "line_start": 1,
                "line_end": 3,
            },
        )
        edge = graph["edges"][0]
        self.assertEqual(set(edge), {"id", "source_node_id", "target_node_id", "relation", "confidence", "line"})
        self.assertEqual((edge["source_node_id"], edge["target_node_id"]), ("file:a.json", "file:b.json"))
        self.assertEqual((edge["relation"], edge["confidence"], edge["line"]), ("schema_ref", "EXTRACTED", 2))
        self.assertEqual(graph["warnings"], [])

    def test_input_order_does_not_change_the_result(self):
        files = {"b.yaml": "x: c/d.yaml\n", "a.yaml": "x: b.yaml\ny: b.yaml\n", "c/d.yaml": ""}
        graph = resource_graph(files)
        self.assertEqual(graph, resource_graph(dict(reversed(files.items()))))
        self.assertEqual([node["path"] for node in graph["nodes"]], ["a.yaml", "b.yaml", "c/d.yaml"])
        self.assertEqual(links(files), {("a.yaml", "b.yaml", "references", 1), ("b.yaml", "c/d.yaml", "references", 1)})

    def test_empty_input(self):
        self.assertEqual(resource_graph({}), {"nodes": [], "edges": [], "warnings": []})

    def test_content_never_reaches_the_result(self):
        marker = "synthetic-private-marker"
        files = {
            "a.json": json.dumps({"$ref": f"{marker}.json", "token": marker}),
            "b.yaml": f"password: {marker}\nx: !include {marker}.yaml\n",
            "c.xml": f"<a><include file='{marker}.xml'/>{marker}</b>",
            "d.sql": f"\\i {marker}.sql\n",
            ".env": f"KEY={marker}\n",
        }
        graph = resource_graph(files)
        self.assertTrue(graph["warnings"])
        self.assertNotIn(marker, json.dumps(graph))


class ResolutionTests(unittest.TestCase):
    def test_relative_path_wins_over_root_path(self):
        files = {"app/a.yaml": "x: conf/b.yaml", "app/conf/b.yaml": "", "conf/b.yaml": ""}
        self.assertEqual(links(files), {("app/a.yaml", "app/conf/b.yaml", "references", 1)})
        del files["app/conf/b.yaml"]
        self.assertEqual(links(files), {("app/a.yaml", "conf/b.yaml", "references", 1)})

    def test_parent_path_must_stay_inside_the_root(self):
        files = {"app/a.json": '{"$ref": "../b.json"}', "b.json": "{}", "c.json": '{"$ref": "../b.json"}'}
        self.assertEqual(links(files), {("app/a.json", "b.json", "schema_ref", 1)})
        self.assertEqual(resource_graph(files)["warnings"], ["unresolved reference: c.json:1"])

    def test_only_complete_exact_values_match(self):
        files = {
            "a.yaml": "\n".join(
                [
                    "text: see b.yaml for details",
                    "url: https://example.com/b.yaml",
                    "absolute: /b.yaml",
                    "glob: ./*.yaml",
                    "case: B.yaml",
                    "stem: b",
                    "template: ${ROOT}/b.yaml",
                ]
            ),
            "b.yaml": "",
        }
        self.assertEqual(links(files), set())
        self.assertEqual(resource_graph(files)["warnings"], [])

    def test_bare_name_does_not_match_in_another_directory(self):
        self.assertEqual(links({"app/a.yaml": "x: b.yaml", "b.yaml": "", "other/b.yaml": ""}), set())

    def test_duplicate_and_invalid_paths_are_not_guessed(self):
        graph = resource_graph({"a.yaml": "x: b.yaml", "b.yaml": "", "./b.yaml": "", "../c.yaml": "", "/d.yaml": ""})
        self.assertEqual([node["path"] for node in graph["nodes"]], ["a.yaml"])
        self.assertEqual(graph["edges"], [])
        self.assertEqual(graph["warnings"], ["invalid paths skipped: 2", "ambiguous duplicate paths skipped: 1"])

    def test_self_references_are_omitted(self):
        self.assertEqual(links({"a.json": '{"x": {"$ref": "a.json#/y"}, "z": {"$ref": "#/y"}}'}), set())


class JsonTests(unittest.TestCase):
    def test_schema_references_with_fragments_and_escapes(self):
        files = {
            "s/a.json": '{"allOf": [\n{"$ref": "types/b.json#/$defs/x"},\n{"$ref": "my%20c.json"},\n'
            '{"$ref": ".\\/d.json"}]}',
            "s/types/b.json": "{}",
            "s/my c.json": "{}",
            "s/d.json": "{}",
        }
        self.assertEqual(
            links(files),
            {
                ("s/a.json", "s/types/b.json", "schema_ref", 2),
                ("s/a.json", "s/my c.json", "schema_ref", 3),
                ("s/a.json", "s/d.json", "schema_ref", 4),
            },
        )

    def test_schema_references_do_not_fall_back_to_the_root(self):
        self.assertEqual(links({"s/a.json": '{"$ref": "s/b.json"}', "s/b.json": "{}"}), set())

    def test_comments_keys_and_extends(self):
        files = {
            "app/tsconfig.json": '{\n// "x": "../no.json"\n/* "../no.json"\n*/\n"extends": "../base.json",\n'
            '"../no.json": true}',
            "base.json": "{}",
            "no.json": "{}",
        }
        self.assertEqual(links(files), {("app/tsconfig.json", "base.json", "extends", 5)})

    def test_malformed_and_deep_documents_are_bounded(self):
        graph = resource_graph({"a.json": '{"x": ["b.json"', "b.json": "[" * 5_000})
        self.assertEqual(graph["warnings"], ["malformed collection: a.json", "nesting limit reached: b.json"])


class YamlTests(unittest.TestCase):
    def test_kustomize_files_and_directories(self):
        files = {
            "overlay/kustomization.yaml": "resources:\n- ../base\n- service.yaml\npatches:\n  - path: patch.yaml\n"
            "    target:\n      kind: Deployment\nconfigMapGenerator:\n- name: settings\n"
            "  files: [app.ini=conf/app.ini]\n",
            "base/kustomization.yml": "",
            "overlay/service.yaml": "",
            "overlay/patch.yaml": "",
            "overlay/conf/app.ini": "",
        }
        source = "overlay/kustomization.yaml"
        self.assertEqual(
            links(files),
            {
                (source, "base/kustomization.yml", "includes", 2),
                (source, "overlay/service.yaml", "includes", 3),
                (source, "overlay/patch.yaml", "references", 5),
                (source, "overlay/conf/app.ini", "references", 10),
            },
        )

    def test_ambiguous_kustomize_directory_is_reported(self):
        files = {"kustomization.yaml": "resources: [base]", "base/kustomization.yaml": "", "base/kustomization.yml": ""}
        graph = resource_graph(files)
        self.assertEqual(graph["edges"], [])
        self.assertEqual(graph["warnings"], ["unresolved reference: kustomization.yaml:1"])

    def test_helm_dependencies_and_chart_files(self):
        files = {
            "charts/app/Chart.yaml": "dependencies:\n  - name: common\n    repository: file://../common\n",
            "charts/common/Chart.yaml": "name: common\n",
            "charts/app/templates/map.yaml": 'data:\n  {{ .Files.Get "conf/app.toml" | quote }}\n'
            "  {{- if .Values.x }}\n",
            "charts/app/conf/app.toml": "",
        }
        graph = resource_graph(files)
        self.assertEqual(
            links(files),
            {
                ("charts/app/Chart.yaml", "charts/common/Chart.yaml", "includes", 3),
                ("charts/app/templates/map.yaml", "charts/app/conf/app.toml", "references", 2),
            },
        )
        self.assertEqual(graph["warnings"], [])

    def test_compose_and_pipeline_references(self):
        files = {
            "compose.yaml": "services:\n  web:\n    extends:\n      file: common.yaml\n    volumes:\n"
            "      - ./conf/web.conf:/etc/web.conf:ro\n",
            "common.yaml": "",
            "conf/web.conf": "",
            ".gitlab-ci.yml": "include:\n  - local: '/ci/build.yml'\n",
            "ci/build.yml": "",
            ".github/workflows/main.yml": "jobs:\n  a:\n    steps:\n      - uses: ./.github/actions/setup\n",
            ".github/actions/setup/action.yml": "",
        }
        self.assertEqual(
            links(files),
            {
                ("compose.yaml", "common.yaml", "extends", 4),
                ("compose.yaml", "conf/web.conf", "references", 6),
                (".gitlab-ci.yml", "ci/build.yml", "includes", 2),
                (".github/workflows/main.yml", ".github/actions/setup/action.yml", "includes", 4),
            },
        )

    def test_block_scalars_comments_and_multiline_quotes_are_not_references(self):
        files = {
            "a.yaml": "script: |\n  x: b.yaml\n\n  - b.yaml\n# x: b.yaml\ntext: 'first\n  x: b.yaml\n  last'\n"
            'real: "b.yaml" # note\n',
            "b.yaml": "",
        }
        self.assertEqual(links(files), {("a.yaml", "b.yaml", "references", 9)})

    def test_include_tag_flow_mapping_and_schema_reference(self):
        files = {
            "a.yaml": "one: !include b.yaml\ntwo: {\n  $ref: 'c.yaml#/x', other: [d.yaml]\n}\nthree: d.yaml\n",
            "b.yaml": "",
            "c.yaml": "",
            "d.yaml": "",
        }
        self.assertEqual(
            links(files),
            {
                ("a.yaml", "b.yaml", "includes", 1),
                ("a.yaml", "c.yaml", "schema_ref", 3),
                ("a.yaml", "d.yaml", "references", 3),
            },
        )


class XmlTests(unittest.TestCase):
    def test_includes_schemas_and_generic_resources(self):
        files = {
            "conf/a.xml": '<?xml version="1.0" encoding="ISO-8859-1"?>\n'
            '<root xmlns:xi="http://www.w3.org/2001/XInclude" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"\n'
            ' xsi:schemaLocation="urn:example a.xsd">\n'
            '<xi:include href="b.xml#part"/>\n<file>../logging.xml</file>\n<!-- <include file="no.xml"/> -->\n</root>',
            "conf/a.xsd": "<schema/>",
            "conf/b.xml": "<b/>",
            "conf/no.xml": "<no/>",
            "logging.xml": "<l/>",
        }
        self.assertEqual(
            links(files),
            {
                ("conf/a.xml", "conf/a.xsd", "schema_ref", 2),
                ("conf/a.xml", "conf/b.xml", "includes", 4),
                ("conf/a.xml", "logging.xml", "references", 5),
            },
        )

    def test_build_files(self):
        files = {
            "pom.xml": "<project><modules>\n<module>app</module></modules></project>",
            "app/pom.xml": "<project><parent>\n<relativePath>../pom.xml</relativePath></parent></project>",
            "app/app.csproj": '<Project><Import Project="..\\build\\common.props"/></Project>',
            "build/common.props": "<Project/>",
        }
        self.assertEqual(
            links(files),
            {
                ("pom.xml", "app/pom.xml", "includes", 2),
                ("app/pom.xml", "pom.xml", "extends", 2),
                ("app/app.csproj", "build/common.props", "includes", 1),
            },
        )

    def test_internal_entities_are_rejected_and_external_ones_only_linked(self):
        graph = resource_graph(
            {
                "a.xml": '<!DOCTYPE a [<!ENTITY x "b.xml">]><a>&x;</a>',
                "b.xml": '<!DOCTYPE b [<!ENTITY c SYSTEM "c.xml">]><b>&c;</b>',
                "c.xml": "<c>",
            }
        )
        self.assertEqual(graph["warnings"], ["internal XML entities are not supported: a.xml", "malformed XML: c.xml"])
        self.assertEqual(
            [(edge["source_node_id"], edge["target_node_id"]) for edge in graph["edges"]],
            [("file:b.xml", "file:c.xml")],
        )


class LineFormatTests(unittest.TestCase):
    def test_sql_includes_ignore_comments_and_strings(self):
        files = {
            "db/all.sql": "-- \\i no.sql\n/*\n\\i no.sql\n*/\nSELECT '\n\\i no.sql\n';\n\\ir one.sql\n"
            "@@two.sql;\n\\i db/three.sql\nSOURCE 'four.sql';\nSTART TRANSACTION;\n"
            "DO $x$\n\\i no.sql\n$x$;\n",
            **{f"db/{name}.sql": "" for name in ("no", "one", "two", "three", "four")},
        }
        graph = resource_graph(files)
        self.assertEqual(
            links(files),
            {
                ("db/all.sql", "db/one.sql", "includes", 8),
                ("db/all.sql", "db/two.sql", "includes", 9),
                ("db/all.sql", "db/three.sql", "includes", 10),
                ("db/all.sql", "db/four.sql", "includes", 11),
            },
        )
        self.assertEqual(graph["warnings"], [])

    def test_ini_toml_properties_and_requirements(self):
        files = {
            "a.ini": '; x = no.conf\n[include]\npath = b.conf\n[log]\nfile = "log/c.conf"\n',
            "b.conf": "include log/c.conf;\n",
            "log/c.conf": "",
            "no.conf": "",
            "d.toml": '[tool]\nfiles = [\n  "a.ini", # note\n]\ntext = """\nx = "no.conf"\n"""\n',
            "e.properties": "logging.config: log/c.conf\n",
            "requirements-dev.txt": "-r requirements.txt\n",
            "requirements.txt": "",
        }
        self.assertEqual(
            links(files),
            {
                ("a.ini", "b.conf", "includes", 3),
                ("a.ini", "log/c.conf", "references", 5),
                ("b.conf", "log/c.conf", "includes", 1),
                ("d.toml", "a.ini", "references", 3),
                ("e.properties", "log/c.conf", "references", 1),
                ("requirements-dev.txt", "requirements.txt", "includes", 1),
            },
        )


class LimitTests(unittest.TestCase):
    def test_file_limits_are_reported(self):
        with patch.object(resources, "MAX_FILES", 1):
            graph = resource_graph({"b.yaml": "", "a.yaml": ""})
        self.assertEqual([node["path"] for node in graph["nodes"]], ["a.yaml"])
        self.assertEqual(graph["warnings"], ["file limit reached; files skipped: 1"])
        with patch.object(resources, "MAX_FILE_CHARS", 5):
            graph = resource_graph({"a.yaml": "x: b.yaml", "b.yaml": ""})
        self.assertEqual((graph["edges"], graph["warnings"]), ([], ["file too large to scan: a.yaml"]))

    def test_total_edge_and_warning_limits(self):
        files = {"a.yaml": "x: b.yaml\ny: c.yaml", "b.yaml": "", "c.yaml": ""}
        with patch.object(resources, "MAX_TOTAL_CHARS", 5):
            graph = resource_graph(files)
        self.assertEqual(graph["edges"], [])
        self.assertEqual(graph["warnings"], ["total content limit reached; remaining files were not scanned"])
        with patch.object(resources, "MAX_EDGES", 1):
            graph = resource_graph(files)
        self.assertEqual(len(graph["edges"]), 1)
        self.assertEqual(graph["warnings"], ["edge limit reached; remaining references were not recorded"])
        with patch.object(resources, "MAX_WARNINGS", 3):
            graph = resource_graph({"a.sql": "".join(f"\\i missing{number}.sql\n" for number in range(9))})
        self.assertEqual(len(graph["warnings"]), 3)
        self.assertEqual(graph["warnings"][-1], "warning limit reached; further warnings omitted")


if __name__ == "__main__":
    unittest.main()
