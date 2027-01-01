"""Container mounts become exact runtime roots or are rejected as a whole."""

import unittest

from octryx_code_intelligence.deployment_mounts import runtime_roots_from_mounts
from octryx_code_intelligence.graph_assembly import code_graph, portable_graph
from octryx_code_intelligence.snapshot import Snapshot

VOLUMES = {"config": "deploy/config", "data": "data", "repo": ""}


def mount(path="/opt/app", name="config", **fields):
    return {"name": name, "mountPath": path, **fields}


def convert(*mounts, volumes=None):
    return runtime_roots_from_mounts(mounts, volumes=VOLUMES if volumes is None else volumes)


class ConversionTests(unittest.TestCase):
    def test_mounts_bind_to_their_volume_directories(self):
        roots = convert(mount(), mount("/srv/data", "data"), mount("/srv/repo", "repo"))
        self.assertEqual(roots, {"/opt/app": "deploy/config", "/srv/data": "data", "/srv/repo": ""})

    def test_sub_path_selects_a_directory_in_the_volume(self):
        roots = convert(mount(subPath="blue/etc"), mount("/srv/repo", "repo", subPath="green"))
        self.assertEqual(roots, {"/opt/app": "deploy/config/blue/etc", "/srv/repo": "green"})

    def test_an_empty_sub_path_is_the_volume_root(self):
        self.assertEqual(convert(mount(subPath="")), convert(mount()))

    def test_any_iterable_is_accepted_and_inputs_are_not_changed(self):
        rows, volumes = [mount(subPath="blue")], dict(VOLUMES)
        roots = runtime_roots_from_mounts(iter(rows), volumes=volumes)
        self.assertEqual(roots, {"/opt/app": "deploy/config/blue"})
        self.assertEqual((rows, volumes), ([mount(subPath="blue")], VOLUMES))

    def test_no_mounts_give_no_roots(self):
        self.assertEqual(convert(), {})

    def test_fields_without_an_effect_on_paths_are_accepted(self):
        row = mount(readOnly=True, recursiveReadOnly="Disabled", mountPropagation="None")
        self.assertEqual(convert(row), {"/opt/app": "deploy/config"})

    def test_one_volume_can_have_several_separate_mounts(self):
        self.assertEqual(convert(mount("/a"), mount("/b")), {"/a": "deploy/config", "/b": "deploy/config"})

    def test_a_shared_name_prefix_is_not_nesting(self):
        self.assertEqual(set(convert(mount("/opt/app"), mount("/opt/app-data", "data"))), {"/opt/app", "/opt/app-data"})


class RejectionTests(unittest.TestCase):
    def assert_rejected(self, *mounts, volumes=None):
        with self.assertRaises(ValueError):
            convert(*mounts, volumes=volumes)

    def test_unknown_volumes(self):
        for name in ("other", "Config", "", None, 1, ["config"]):
            with self.subTest(name=name):
                self.assert_rejected(mount(name=name))
        self.assert_rejected(mount(), volumes={})

    def test_an_unknown_mount_is_not_skipped(self):
        for path in ("/opt/app/conf", "/srv/other"):
            with self.subTest(path=path):
                self.assert_rejected(mount(), mount(path, "other"))

    def test_nested_mounts_in_any_order(self):
        for outer, inner in (("/opt/app", "/opt/app/conf"), ("/opt", "/opt/app/conf/x"), ("/", "/opt")):
            rows = (mount(outer), mount(inner, "data"))
            for ordered in (rows, rows[::-1]):
                with self.subTest(ordered=ordered):
                    self.assert_rejected(*ordered)

    def test_duplicate_mount_paths(self):
        for name in ("config", "data"):
            with self.subTest(name=name):
                self.assert_rejected(mount(), mount(name=name))

    def test_dynamic_sub_paths(self):
        for value in ("$(POD_NAME)", "blue", "", None):
            with self.subTest(value=value):
                self.assert_rejected(mount(subPathExpr=value))

    def test_malformed_sub_paths(self):
        values = (
            "/blue", "/", ".", "..", "../blue", "blue/..", "a/../b", "./blue", "blue/", "a//b", "a\\b", "C:/a", "a\n",
            "a/*", "$(NAME)", "${NAME}", "$NAME", "{{ .Values.path }}", "a" * 1_025, None, 1,
        )  # fmt: skip
        for name in ("config", "repo"):
            for value in values:
                with self.subTest(name=name, value=value):
                    self.assert_rejected(mount(name=name, subPath=value))

    def test_malformed_mount_paths(self):
        paths = (
            "", "opt/app", "/opt/app/", "//opt", "/opt//app", "/opt/./app", "/opt/../app", "C:/app", "\\opt", "/opt\n",
            "/opt/*", "${APP_DIR}", "$APP_DIR", "$(APP_DIR)", "/opt/${APP_DIR}", "/opt/$(APP_DIR)",
            "{{ .Values.path }}", "/opt/{{ .Values.path }}", "/" + "a" * 1_024, None, 1, ["/opt"],
        )  # fmt: skip
        for path in paths:
            with self.subTest(path=path):
                self.assert_rejected(mount(path))

    def test_malformed_volume_directories_even_when_unused(self):
        directories = (
            ".", "..", "../a", "a/..", "./a", "a/", "a//b", "/a", "a\\b", "C:/a", "a\n", "${ROOT}/a", "$(ROOT)",
            "{{ .Values.dir }}", None, 1,
        )  # fmt: skip
        for directory in directories:
            with self.subTest(directory=directory):
                self.assert_rejected(volumes={"unused": directory})
                self.assert_rejected(mount(subPath="blue"), volumes={"config": directory})

    def test_malformed_volume_names(self):
        for name in ("", "Config", "-a", "a-", "a.b", "a\n", "a" * 64, "{{ .Values.name }}", "${NAME}", None, 1):
            with self.subTest(name=name):
                self.assert_rejected(mount(name=name), volumes={name: "a"})

    def test_malformed_rows(self):
        rows = (
            None, "config", [], {}, {"name": "config"}, {"mountPath": "/opt/app"}, mount(subpath="blue"),
            mount(unexpected=True),
        )  # fmt: skip
        for row in rows:
            with self.subTest(row=row):
                self.assert_rejected(row)

    def test_a_combined_directory_over_the_length_limit(self):
        self.assert_rejected(mount(subPath="b" * 600), volumes={"config": "a" * 600})

    def test_errors_do_not_repeat_input_values(self):
        for row in (mount("sentinel"), mount(name="sentinel"), mount(subPath="/sentinel"), mount(sentinel=1)):
            with self.subTest(row=row), self.assertRaises(ValueError) as caught:
                convert(row)
            self.assertNotIn("sentinel", str(caught.exception))


class GraphIntegrationTests(unittest.TestCase):
    FILES = {
        "app.ini": "\ninput=/mnt/app/rules.json\n",
        "deploy/blue/rules.json": "{}",
        "deploy/green/rules.json": "{}",
    }

    def roots(self, sub_path):
        row = mount("/mnt/app", "settings", subPath=sub_path)
        return runtime_roots_from_mounts([row], volumes={"settings": "deploy"})

    def host_graph(self, **options):
        resources = [{"path": path, "size_bytes": len(text)} for path, text in self.FILES.items()]
        return code_graph([], {}, resources, self.FILES, **options)

    def test_portable_graph_and_snapshot_follow_the_selected_mount(self):
        for color in ("blue", "green"):
            options = {"runtime_roots": self.roots(color)}
            graphs = (
                portable_graph(self.FILES, **options),
                Snapshot.from_files("repo", "rev", self.FILES, **options).as_dict(),
            )
            for graph in graphs:
                with self.subTest(color=color, graph=type(graph)):
                    rows = [row for row in graph["edges"] if row["relation"] == "runtime_reference"]
                    self.assertEqual([row["target_node_id"] for row in rows], [f"file:deploy/{color}/rules.json"])

    def test_code_graph_resolves_an_otherwise_unresolved_reference(self):
        self.assertEqual(self.host_graph()["resource_diagnostics"]["unresolved_runtime_count"], 1)
        graph = self.host_graph(runtime_roots=self.roots("green"))
        rows = [(row["source"], row["target"]) for row in graph["edges"] if row["kind"] == "runtime_reference"]
        self.assertEqual(rows, [("file:app.ini", "file:deploy/green/rules.json")])
        self.assertEqual(graph["resource_diagnostics"]["unresolved_runtime_count"], 0)

    def test_a_missing_target_below_a_mount_stays_unresolved(self):
        graph = self.host_graph(runtime_roots=self.roots("red"))
        self.assertEqual([row for row in graph["edges"] if row["kind"] == "runtime_reference"], [])
        self.assertEqual(graph["resource_diagnostics"]["unresolved_runtime_count"], 1)


if __name__ == "__main__":
    unittest.main()
