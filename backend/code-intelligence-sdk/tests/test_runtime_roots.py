"""Explicit runtime directory bindings resolve exactly or stay unresolved."""

import unittest

from octryx_code_intelligence.deployment import configuration_graph, configuration_report

SOURCE = "env/a.properties"


def resolve(content, targets, roots=None):
    """Return the runtime targets and the unresolved count of one configuration file."""
    files = {SOURCE: content, **dict.fromkeys(targets, "")}
    graph, diagnostics = configuration_report(files, runtime_roots=roots)
    found = {row["target_node_id"][5:] for row in graph["edges"] if row["relation"] == "runtime_reference"}
    return found, diagnostics.unresolved


class BindingTests(unittest.TestCase):
    def test_a_mount_selects_one_of_several_suffix_matches(self):
        content = "load=/opt/app/conf/run.ini\n"
        targets = ("a/conf/run.ini", "b/conf/run.ini")
        self.assertEqual(resolve(content, targets), (set(), 1))
        self.assertEqual(resolve(content, targets, {"/opt/app": "b"}), ({"b/conf/run.ini"}, 0))

    def test_both_variable_spellings_use_the_token(self):
        targets = ("a/conf/run.ini", "b/conf/run.ini")
        for value in ("${APP_DIR}/conf/run.ini", "$APP_DIR/conf/run.ini", '"${APP_DIR}/conf/run.ini"'):
            with self.subTest(value=value):
                self.assertEqual(resolve(f"load={value}\n", targets, {"${APP_DIR}": "a"}), ({"a/conf/run.ini"}, 0))

    def test_the_longest_mount_wins_in_any_order(self):
        targets = ("a/conf/run.ini", "b/run.ini")
        bindings = [("/opt", "x"), ("/opt/app", "a"), ("/opt/app/conf", "b")]
        for ordered in (bindings, bindings[::-1]):
            with self.subTest(ordered=ordered):
                self.assertEqual(resolve("load=/opt/app/conf/run.ini\n", targets, dict(ordered)), ({"b/run.ini"}, 0))

    def test_mounts_match_whole_segments_only(self):
        content = "load=/opt/application/conf/run.ini\n"
        self.assertEqual(resolve(content, ["conf/run.ini"], {"/opt/app": "a"}), ({"conf/run.ini"}, 0))

    def test_redundant_separators_do_not_avoid_a_binding(self):
        for value in ("/opt//app/conf/run.ini", "/opt/./app/conf/run.ini"):
            with self.subTest(value=value):
                found = resolve(f"load={value}\n", ["conf/run.ini"], {"/opt/app": "a"})
                self.assertEqual(found, (set(), 1))

    def test_repository_root_and_filesystem_root(self):
        content = "load=/opt/app/run.ini\n"
        self.assertEqual(resolve(content, ["run.ini"], {"/opt/app": ""}), ({"run.ini"}, 0))
        self.assertEqual(resolve(content, ["root/opt/app/run.ini"], {"/": "root"}), ({"root/opt/app/run.ini"}, 0))

    def test_bound_edges_keep_the_candidate_label(self):
        files = {SOURCE: "\nload=/opt/app/run.ini\n", "a/run.ini": ""}
        rows = configuration_graph(files, runtime_roots={"/opt/app": "a"})["edges"]
        self.assertEqual([(row["confidence"], row["line"]) for row in rows], [("INFERRED", 2)])


class UnresolvedTests(unittest.TestCase):
    def test_a_missing_bound_target_does_not_fall_back(self):
        cases = (("/opt/app", {"/opt/app": "a"}), ("${APP_DIR}", {"${APP_DIR}": "a"}))
        for prefix, roots in cases:
            with self.subTest(prefix=prefix):
                content = f"load={prefix}/conf/run.ini\n"
                self.assertEqual(resolve(content, ["b/conf/run.ini"]), ({"b/conf/run.ini"}, 0))
                self.assertEqual(resolve(content, ["b/conf/run.ini"], roots), (set(), 1))

    def test_a_shorter_mount_is_not_tried_after_the_longest(self):
        roots = {"/opt": "a", "/opt/conf": "b"}
        self.assertEqual(resolve("load=/opt/conf/run.ini\n", ["a/conf/run.ini"], roots), (set(), 1))

    def test_neither_base_name_nor_source_folder_is_evidence(self):
        targets = ("env/run.ini", "a/other/run.ini")
        self.assertEqual(resolve("load=/opt/app/run.ini\n", targets, {"/opt/app": "a"}), (set(), 1))

    def test_traversal_in_a_value_stays_unresolved(self):
        targets = ("a/run.ini", "run.ini", "conf/run.ini")
        for value in ("/opt/app/../run.ini", "/opt/app/x/../run.ini", "${APP_DIR}/../conf/run.ini"):
            with self.subTest(value=value):
                roots = {"/opt/app": "a", "${APP_DIR}": "a"}
                self.assertEqual(resolve(f"load={value}\n", targets, roots), (set(), 1))

    def test_duplicate_supplied_paths_stay_unresolved(self):
        targets = ("a/run.ini", "./a/run.ini")
        self.assertEqual(resolve("load=/opt/app/run.ini\n", targets, {"/opt/app": "a"}), (set(), 1))


class DefinitionTests(unittest.TestCase):
    USE = "load=${APP_DIR}/conf/run.ini\n"
    TARGETS = ("a/conf/run.ini",)

    def test_a_local_literal_definition_uses_the_mount(self):
        content = "BASE=/opt/app\nload=${BASE}/conf/run.ini\n"
        targets = ("a/conf/run.ini", "b/conf/run.ini")
        self.assertEqual(resolve(content, targets, {"/opt/app": "a"}), ({"a/conf/run.ini"}, 0))

    def test_a_definition_that_contradicts_the_token_stays_unresolved(self):
        for definition in ("/srv/other", "../a", "/opt/app/../app"):
            for use in (self.USE, "SUB=${APP_DIR}/conf\nload=${SUB}/run.ini\n"):
                with self.subTest(definition=definition, use=use):
                    content = f"APP_DIR={definition}\n{use}"
                    roots = {"${APP_DIR}": "a", "/opt/app": "a"}
                    self.assertEqual(resolve(content, self.TARGETS, roots), (set(), 1))

    def test_a_definition_that_agrees_with_the_token_resolves(self):
        roots = {"${APP_DIR}": "a", "/opt/app": "a"}
        self.assertEqual(resolve("APP_DIR=/opt/app\n" + self.USE, self.TARGETS, roots), ({"a/conf/run.ini"}, 0))

    def test_local_definition_needs_a_verifiable_mount_for_a_bound_token(self):
        content = "APP_DIR=/opt/app\n" + self.USE
        self.assertEqual(resolve(content, self.TARGETS, {"${APP_DIR}": "a"}), (set(), 1))

    def test_repeated_definitions_stay_unresolved(self):
        content = "APP_DIR=/opt/app\nAPP_DIR=/opt/app\n" + self.USE
        self.assertEqual(resolve(content, self.TARGETS, {"${APP_DIR}": "a", "/opt/app": "a"}), (set(), 1))


class ValidationTests(unittest.TestCase):
    def test_malformed_keys_are_rejected(self):
        keys = (
            "", "opt/app", "/opt/app/", "//opt", "/opt//app", "/opt/./app", "/opt/../app", "/opt/*", "/opt/a b",
            "C:/app", "\\opt", "/opt\n", "$APP_DIR", "${}", "${APP_DIR", "${APP_DIR}/conf", "/opt/${APP_DIR}",
            "${APP_DIR:-/opt}", "/" + "a" * 1_024, None, 1,
        )  # fmt: skip
        for key in keys:
            with self.subTest(key=key), self.assertRaises(ValueError):
                configuration_report({}, runtime_roots={key: "a"})

    def test_malformed_directories_are_rejected(self):
        directories = (
            ".", "..", "../a", "a/..", "a/../b", "./a", "a/", "a//b", "/a", "a\\b", "C:/a", "a\n", "a/*", "${ROOT}/a",
            "a" * 1_025, None, 1,
        )  # fmt: skip
        for directory in directories:
            with self.subTest(directory=directory), self.assertRaises(ValueError):
                configuration_graph({}, runtime_roots={"/opt/app": directory})

    def test_no_bindings_preserve_the_default_result(self):
        files = {SOURCE: "one=/opt/conf/run.ini\ntwo=${ROOT}/none.ini\n", "conf/run.ini": ""}
        expected = configuration_report(files)
        for roots in (None, {}, {"/srv/unused": "a"}):
            with self.subTest(roots=roots):
                self.assertEqual(configuration_report(files, runtime_roots=roots), expected)


if __name__ == "__main__":
    unittest.main()
