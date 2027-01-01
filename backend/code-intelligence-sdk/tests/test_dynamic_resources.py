"""Bounded local substitutions and rejection of ambiguous paths."""

import unittest

from octryx_code_intelligence.deployment import configuration_graph
from octryx_code_intelligence.resources import MAX_FILE_CHARS, resource_graph


def edges(files, graph=configuration_graph):
    return {
        (row["target_node_id"][5:], row["relation"], row["line"], row["confidence"]) for row in graph(files)["edges"]
    }


class ScriptTests(unittest.TestCase):
    def test_script_directory_and_chain_are_relative_to_the_script(self):
        script = (
            '#!/bin/sh\nset -eu\nHERE="$(dirname "$0")"\nBASE="${HERE}/../etc"\nNAME=init\nsource "$BASE/${NAME}.sh"\n'
        )
        files = {"app/bin/run.sh": script, "app/etc/init.sh": "", "etc/init.sh": ""}
        self.assertEqual(edges(files, resource_graph), {("app/etc/init.sh", "includes", 6, "INFERRED")})

    def test_foreign_assignments_and_unstable_values_cannot_anchor_a_script(self):
        assign = 'ROOT=$(dirname "$0")\n'
        use = '. "$ROOT/setup.sh"\n'
        for script in (
            use + assign,
            "cat <<EOF\n" + assign + "EOF\n" + use,
            "if test -f marker; then\n" + assign + "fi\n" + use,
            assign + "unset ROOT\n" + use,
            assign + "true; ROOT=/tmp\n" + use,
            assign + "read ROOT\n" + use,
            assign + ". '$ROOT/setup.sh'\n",
        ):
            with self.subTest(script=script):
                self.assertFalse(edges({"bin/a.sh": script, "bin/setup.sh": ""}))

    def test_self_expansion_and_expression_growth_are_bounded(self):
        script = "A=$A\nB0=part\n" + "".join(f'B{i + 1}="$B{i}$B{i}"\n' for i in range(300))
        self.assertFalse(edges({"bin/a.sh": script + '. "$A/setup.sh"\n', "bin/setup.sh": ""}))


class DeploymentTests(unittest.TestCase):
    def test_duplicate_targets_and_discarded_chart_metadata_preserve_ambiguity(self):
        files = {"a.env": "load=/srv/conf/run.ini", "conf/run.ini": "", "b/conf/run.ini": "", "./b/conf/run.ini": ""}
        self.assertFalse(edges(files))
        manifest = "apiVersion: argoproj.io/v1alpha1\nkind: Application\nspec:\n  source:\n    path: app\n"
        self.assertFalse(
            edges(
                {"argo.yml": manifest, "app/Chart.yaml": "name: x", "nested/app/Chart.yaml": " " * (MAX_FILE_CHARS + 1)}
            )
        )

    def test_relative_values_with_two_possible_bases_stay_unresolved(self):
        files = {"env/a.env": "ROOT=conf\nINPUT=$ROOT/data.json", "conf/data.json": "", "env/conf/data.json": ""}
        self.assertFalse(edges(files))
        self.assertTrue(configuration_graph(files)["warnings"])

    def test_config_variables_resolve_locally_without_inventing_a_mount(self):
        files = {
            "app/run.properties": "root=../cfg\nfolder=${root}/cli\nload=${folder}/init.yml\n",
            "cfg/cli/init.yml": "",
            "other/cli/init.yml": "",
        }
        self.assertEqual(edges(files), {("cfg/cli/init.yml", "runtime_reference", 3, "INFERRED")})

    def test_unsafe_or_ambiguous_substitutions_do_not_fall_back_to_the_suffix(self):
        for content in (
            "root=one\nroot=two\n",
            "root=${root}\n",
            "root=https://example.org\n",
            "root=../../escape\n",
        ):
            with self.subTest(content=content):
                self.assertFalse(edges({"app/a.properties": content + "load=${root}/conf/a.yml", "conf/a.yml": ""}))

    def test_oversized_files_continue_to_count_when_resolving_ambiguous_runtime_paths(self):
        files = {"app/a.ini": "load=/opt/conf/a.yml", "conf/a.yml": "", "b/conf/a.yml": " " * (MAX_FILE_CHARS + 1)}
        self.assertFalse(edges(files))
        self.assertTrue(configuration_graph(files)["warnings"])


class ChartTests(unittest.TestCase):
    def test_files_require_a_template_action_in_the_owning_chart(self):
        for value in (
            '{{/* .Files.Get "data.txt" */}}',
            'text .Files.Get "data.txt"',
            '{{ range .Values.items }}{{ .Files.Get "data.txt" }}{{ end }}',
            '{{ .Files.Get "../data.txt" }}',
            '{{ .Files.Get "templates/data.txt" }}',
            '{{ `.Files.Get "data.txt"` }}',
        ):
            with self.subTest(value=value):
                self.assertFalse(
                    edges(
                        {
                            "app/Chart.yaml": "name: a",
                            "app/templates/a.yaml": value,
                            "app/data.txt": "",
                            "app/templates/data.txt": "",
                            "data.txt": "",
                        }
                    )
                )

    def test_helm_literal_root_inside_a_range(self):
        value = '{{ range .Values.items }}\n{{ $.Files.Get "data.txt" }}\n{{ end }}'
        self.assertEqual(
            edges({"app/Chart.yaml": "name: a", "app/templates/a.yaml": value, "app/data.txt": ""}),
            {("app/data.txt", "references", 2, "EXTRACTED")},
        )
