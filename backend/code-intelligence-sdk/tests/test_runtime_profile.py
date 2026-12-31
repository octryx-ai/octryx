"""A runtime profile is an immutable, unambiguous set of bindings for one environment."""

import copy
import pickle
import unittest
from collections.abc import Mapping
from dataclasses import FrozenInstanceError

from octryx_code_intelligence.deployment import configuration_report
from octryx_code_intelligence.runtime_profile import MAX_BINDINGS, RuntimeProfile

VOLUMES = {"config": "deploy/config", "data": "data", "repo": ""}


def mount(path="/opt/app", name="config", **fields):
    return {"name": name, "mountPath": path, **fields}


def profile(*mounts, roots=None, volumes=None, name="dev"):
    return RuntimeProfile(name, {} if roots is None else roots, mounts, VOLUMES if volumes is None else volumes)


class RepeatedKeys(Mapping):
    """A mapping that reports one key twice."""

    def __init__(self, key, *values):
        self.key, self.values_ = key, values

    def __getitem__(self, key):
        return self.values_[-1]

    def __iter__(self):
        return iter([self.key] * len(self.values_))

    def __len__(self):
        return len(self.values_)

    def items(self):
        return [(self.key, value) for value in self.values_]


class BindingTests(unittest.TestCase):
    def test_an_empty_profile_has_no_bindings(self):
        self.assertEqual(RuntimeProfile("dev", {}).bindings(), {})

    def test_roots_variables_and_mounts_are_combined(self):
        value = profile(mount(), mount("/srv/repo", "repo"), roots={"/etc/app": "etc", "${APP_DIR}": "app"})
        self.assertEqual(
            value.bindings(),
            {"/etc/app": "etc", "${APP_DIR}": "app", "/opt/app": "deploy/config", "/srv/repo": ""},
        )

    def test_sub_paths_select_a_directory_in_the_volume(self):
        value = profile(mount(subPath="blue/etc"), mount("/srv/repo", "repo", subPath="green"))
        self.assertEqual(value.bindings(), {"/opt/app": "deploy/config/blue/etc", "/srv/repo": "green"})

    def test_one_volume_can_have_separate_mounts(self):
        value = profile(mount("/a", subPath="one"), mount("/b", subPath="two"))
        self.assertEqual(value.bindings(), {"/a": "deploy/config/one", "/b": "deploy/config/two"})

    def test_variables_do_not_overlap_the_filesystem_root(self):
        roots = {"/": "image", "${APP_DIR}": "app"}
        self.assertEqual(profile(roots=roots).bindings(), roots)

    def test_a_shared_name_prefix_is_not_an_overlap(self):
        value = profile(mount("/opt/app-data", "data"), roots={"/opt/app": "app"})
        self.assertEqual(value.bindings(), {"/opt/app": "app", "/opt/app-data": "data"})

    def test_mount_options_do_not_change_the_bindings(self):
        row = mount(readOnly=True, recursiveReadOnly="Disabled", mountPropagation="None")
        self.assertEqual(profile(row).bindings(), {"/opt/app": "deploy/config"})

    def test_environments_stay_separate(self):
        files = {"app.ini": "input=/mnt/app/rules.json\n", "blue/rules.json": "{}", "green/rules.json": "{}"}
        profiles = [
            profile(mount("/mnt/app"), volumes={"config": color}, name=name)
            for name, color in (("dev", "blue"), ("prod", "green"))
        ]
        found = []
        for value in profiles:
            graph, _ = configuration_report(files, runtime_roots=value.bindings())
            found.append([row["target_node_id"] for row in graph["edges"] if row["relation"] == "runtime_reference"])
        self.assertEqual(found, [["file:blue/rules.json"], ["file:green/rules.json"]])


class ImmutabilityTests(unittest.TestCase):
    def test_later_input_changes_have_no_effect(self):
        roots, row, volumes = {"${APP_DIR}": "app"}, mount(subPath="blue"), dict(VOLUMES)
        value = RuntimeProfile("dev", roots, (row,), volumes)
        expected = value.bindings()
        roots["/srv"] = "other"
        row["subPath"] = "green"
        volumes["config"] = "other"
        self.assertEqual(value.bindings(), expected)
        self.assertEqual(expected, {"${APP_DIR}": "app", "/opt/app": "deploy/config/blue"})

    def test_fields_and_nested_values_are_read_only(self):
        value = profile(mount(), roots={"/srv": "srv"})
        with self.assertRaises(FrozenInstanceError):
            value.name = "prod"
        for mapping in (value.roots, value.mounts[0], value.volumes):
            with self.subTest(mapping=mapping), self.assertRaises(TypeError):
                mapping["name"] = "other"

    def test_returned_bindings_are_independent(self):
        value = profile(mount())
        value.bindings()["/srv"] = "other"
        self.assertEqual(value.bindings(), {"/opt/app": "deploy/config"})

    def test_equality_and_copies(self):
        value = profile(mount(), roots={"/srv": "srv"})
        self.assertEqual(value, profile(mount(), roots={"/srv": "srv"}))
        self.assertNotEqual(value, profile(mount(), roots={"/srv": "srv"}, name="prod"))
        self.assertEqual(copy.deepcopy(value), value)
        self.assertEqual(pickle.loads(pickle.dumps(value)), value)


class RejectionTests(unittest.TestCase):
    def assert_rejected(self, *mounts, **options):
        with self.assertRaises(ValueError):
            profile(*mounts, **options)

    def test_profile_names(self):
        for name in ("dev", "Prod_2", "pre-prod", "a" * 64):
            with self.subTest(name=name):
                self.assertEqual(profile(name=name).name, name)
        for name in ("", "1dev", "-dev", "a b", "a.b", "a/b", "dev\n", "d\u00e9v", "a" * 65, None, 1):
            with self.subTest(name=name):
                self.assert_rejected(name=name)

    def test_overlapping_prefixes_in_roots_and_mounts(self):
        for outer, inner in (("/opt/app", "/opt/app"), ("/opt", "/opt/app/conf"), ("/", "/opt")):
            for first, second in ((outer, inner), (inner, outer)):
                with self.subTest(first=first, second=second):
                    self.assert_rejected(mount(second), roots={first: "a"})
                    self.assert_rejected(mount(first), mount(second, "data"))
                    if first != second:
                        self.assert_rejected(roots={first: "a", second: "b"})

    def test_an_overlap_with_the_same_target_is_still_rejected(self):
        self.assert_rejected(mount(), roots={"/opt/app": "deploy/config"})
        self.assert_rejected(roots={"/opt": "a", "/opt/app": "a/app"})

    def test_noncanonical_targets(self):
        targets = (
            ".", "..", "../a", "a/../b", "./a", "a/", "a//b", "/a", "a\\b", "C:/a", "a\n", "${X}/a", None, 1,
        )  # fmt: skip
        for target in targets:
            with self.subTest(target=target):
                self.assert_rejected(roots={"/srv": target})
                self.assert_rejected(volumes={"unused": target})
                self.assert_rejected(mount(subPath=target))

    def test_malformed_prefixes(self):
        for path in ("", "opt", "/opt/", "//opt", "/opt/../a", "/opt/*", "$APP_DIR", "${APP_DIR}/a", None, 1):
            with self.subTest(path=path):
                self.assert_rejected(roots={path: "a"})
                self.assert_rejected(mount(path))
        self.assert_rejected(mount("${APP_DIR}"))

    def test_unknown_and_malformed_volumes(self):
        for name in ("other", "Config", "", None, 1, ["config"]):
            with self.subTest(name=name):
                self.assert_rejected(mount(name=name))
        for name in ("", "Config", "a.b", None, 1):
            with self.subTest(volume=name):
                self.assert_rejected(volumes={name: "a"})

    def test_repeated_keys(self):
        self.assert_rejected(volumes=RepeatedKeys("config", "a", "b"))
        self.assert_rejected(roots=RepeatedKeys("/srv", "a", "b"))
        self.assert_rejected(RepeatedKeys("name", "config", "data"))

    def test_malformed_containers(self):
        for value in ([], "text", 1, [("/srv", "a")]):
            with self.subTest(value=value):
                self.assert_rejected(roots=value)
                self.assert_rejected(volumes=value)
                self.assert_rejected(value)
        for mounts in ([mount()], None, mount(), "text"):
            with self.subTest(mounts=mounts), self.assertRaises(ValueError):
                RuntimeProfile("dev", {}, mounts, VOLUMES)
        with self.assertRaises(ValueError):
            RuntimeProfile("dev", None)

    def test_malformed_mount_fields(self):
        rows = (
            {}, {"name": "config"}, {"mountPath": "/opt/app"}, mount(unknown="a"), mount(subPathExpr="blue"),
            mount(readOnly="true"), mount(readOnly=1), mount(readOnly=None), mount(recursiveReadOnly=True),
            mount(mountPropagation="Other"), mount(mountPropagation=["None"]), {**mount(), 1: "a"},
        )  # fmt: skip
        for row in rows:
            with self.subTest(row=row):
                self.assert_rejected(row)

    def test_counts_are_bounded(self):
        size = MAX_BINDINGS
        roots = {f"/r{number}": "a" for number in range(size)}
        volumes = {f"v{number}": "a" for number in range(size)}
        mounts = [mount(f"/m{number}") for number in range(size)]
        self.assertEqual(len(profile(roots=roots, volumes=volumes).bindings()), size)
        self.assertEqual(len(profile(*mounts).bindings()), size)
        self.assert_rejected(roots={**roots, "/extra": "a"})
        self.assert_rejected(volumes={**volumes, "extra": "a"})
        self.assert_rejected(*mounts, mount("/extra"))

    def test_errors_do_not_repeat_input_values(self):
        cases = (
            {"name": "sentinel value"}, {"roots": {"sentinel": "a"}}, {"roots": {"/srv": "/sentinel"}},
            {"roots": {"/sentinel": "a", "/sentinel/b": "b"}}, {"volumes": {"Sentinel": "a"}},
            {"volumes": {"a": "../sentinel"}}, {"mounts": (mount(name="sentinel"),)},
            {"mounts": (mount(sentinel="a"),)}, {"mounts": (mount(mountPropagation="sentinel"),)},
            {"mounts": (mount("/sentinel"),), "roots": {"/sentinel": "a"}},
        )  # fmt: skip
        for case in cases:
            with self.subTest(case=case), self.assertRaises(ValueError) as caught:
                RuntimeProfile(**{"name": "dev", "roots": {}, "volumes": VOLUMES, **case})
            self.assertNotIn("sentinel", str(caught.exception).lower())
            self.assertIsNone(caught.exception.__context__)


if __name__ == "__main__":
    unittest.main()
