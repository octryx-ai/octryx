"""Integration manifests: checked at construction, stable to identify and strict about settings."""

import hashlib
import json
import subprocess
import sys
import unittest
from dataclasses import FrozenInstanceError, replace

from octryx_plugins.integrations import IntegrationCatalog, IntegrationManifest, Setting

TESTS = Setting("enabled_in_tests", "boolean", "Check test files", True)
LIMIT = Setting("max_findings", "integer", "Finding limit", 20)
PREFIX = Setting("title_prefix", "string", "Title prefix", "")
NOT_TEXT = (None, 1, b"text", ["text"])


def manifest(**changes):
    return IntegrationManifest(**{
        "key": "example.checks", "name": "Example checks", "version": "1.0.0",
        "capabilities": ("review.check",), "permissions": ("review.diff.read",),
        "settings": (TESTS, LIMIT, PREFIX), "description": "Checks a diff.", **changes,
    })


class SettingTests(unittest.TestCase):
    def test_a_setting_cannot_change(self):
        with self.assertRaises(FrozenInstanceError):
            TESTS.default = False

    def test_the_default_has_exactly_the_declared_kind(self):
        for kind, default in (("boolean", 1), ("boolean", "true"), ("integer", True), ("integer", 1.0),
                              ("integer", "1"), ("string", 1), ("string", None), ("boolean", None)):
            with self.subTest(kind=kind, default=default), self.assertRaises(ValueError):
                Setting("option", kind, "Option", default)

    def test_invalid_declarations(self):
        for changes in ({"kind": "number"}, {"kind": ["string"]}, {"key": "Upper"}, {"key": "a.b"}, {"key": ""},
                        {"key": "option\n"}, {"key": "a" * 65}, {"label": " "}, {"label": "x" * 121},
                        *({field: value} for field in ("key", "kind", "label") for value in NOT_TEXT)):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                Setting(**{"key": "option", "kind": "string", "label": "Option", "default": "", **changes})

    def test_values_every_json_store_can_keep(self):
        for kind, default in (("string", "a\x00b"), ("string", "\ud800"), ("string", "x" * 4001),
                              ("integer", 2**53), ("integer", -(2**53))):
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                Setting("option", kind, "Option", default)
        self.assertEqual(2**53 - 1, Setting("option", "integer", "Option", 2**53 - 1).default)


class ManifestTests(unittest.TestCase):
    def test_as_dict_is_plain_json(self):
        data = manifest().as_dict()
        self.assertEqual({
            "key": "example.checks", "name": "Example checks", "version": "1.0.0", "description": "Checks a diff.",
            "capabilities": ["review.check"], "permissions": ["review.diff.read"],
            "settings": [
                {"key": "enabled_in_tests", "kind": "boolean", "label": "Check test files", "default": True},
                {"key": "max_findings", "kind": "integer", "label": "Finding limit", "default": 20},
                {"key": "title_prefix", "kind": "string", "label": "Title prefix", "default": ""},
            ],
        }, data)
        self.assertEqual(data, json.loads(json.dumps(data)))

    def test_as_dict_hands_out_a_copy(self):
        subject = manifest()
        subject.as_dict()["permissions"].append("review.write")
        self.assertEqual(("review.diff.read",), subject.permissions)

    def test_a_manifest_cannot_change(self):
        with self.assertRaises(FrozenInstanceError):
            manifest().permissions = ()

    def test_optional_parts(self):
        subject = IntegrationManifest("example.plain", "Plain", "1.0.0", ("review.check",), ())
        self.assertEqual(((), ""), (subject.settings, subject.description))
        self.assertEqual({}, subject.configure({}))

    def test_invalid_text(self):
        cases = {
            "key": ("plain", "Example.checks", "example.", "example..x", "example.checks\n", "a." + "b" * 80),
            "name": ("", " ", " padded", "x" * 121, "a\x00b"),
            "version": ("1", "1.0", "v1.0.0", "1.0.0\n", "\u0661.0.0", "1.0.0-" + "a" * 40),
            "description": ("x" * 1001, "\ud800"),
        }
        for field, values in cases.items():
            for value in (*values, *NOT_TEXT):
                with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                    manifest(**{field: value})

    def test_invalid_capabilities_and_permissions(self):
        for field in ("capabilities", "permissions"):
            for value in ("review.check", ["review.check"], None, ("review",), ("Review.check",), ("review.*",),
                          ("review.check\n",), (1,), ("review.check", "review.check"),
                          tuple(f"review.check{number}" for number in range(51))):
                with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                    manifest(**{field: value})
        with self.assertRaises(ValueError):
            manifest(capabilities=())

    def test_invalid_settings(self):
        for value in ([TESTS], None, (TESTS.key,), (TESTS, replace(TESTS, default=False)), ({"key": "option"},),
                      tuple(replace(TESTS, key=f"option_{number}") for number in range(51))):
            with self.subTest(value=value), self.assertRaises(ValueError):
                manifest(settings=value)


class DigestTests(unittest.TestCase):
    def test_equal_manifests_share_a_sha256_digest(self):
        self.assertRegex(manifest().digest, r"\A[0-9a-f]{64}\Z")
        self.assertEqual(manifest().digest, manifest().digest)

    def test_the_digest_is_stable_across_releases(self):
        # Hosts store this value as consent. A new spelling would revoke every grant.
        subject = IntegrationManifest("example.checks", "Caf\u00e9", "1.0.0", ("review.check",), ("review.diff.read",),
                                      (TESTS,))
        encoded = (
            rb'{"capabilities":["review.check"],"description":"","key":"example.checks","name":"Caf\u00e9",'
            rb'"permissions":["review.diff.read"],"settings":[{"default":true,"key":"enabled_in_tests",'
            rb'"kind":"boolean","label":"Check test files"}],"version":"1.0.0"}')
        self.assertEqual(hashlib.sha256(encoded).hexdigest(), subject.digest)

    def test_every_part_changes_the_digest(self):
        changes = (
            {"key": "example.other"}, {"name": "Other"}, {"version": "1.0.1"}, {"description": ""},
            {"capabilities": ("review.check", "review.report")}, {"permissions": ()},
            {"permissions": ("review.diff.read", "review.write")}, {"settings": ()},
            *({"settings": (replace(TESTS, **part), LIMIT, PREFIX)}
              for part in ({"key": "other"}, {"label": "Other"}, {"default": False})),
            {"settings": (TESTS, replace(LIMIT, kind="string", default="20"), PREFIX)},
        )
        digests = {manifest().digest, *(manifest(**change).digest for change in changes)}
        self.assertEqual(len(changes) + 1, len(digests))


class ConfigureTests(unittest.TestCase):
    def test_defaults_fill_what_is_missing(self):
        values = {"max_findings": 5}
        self.assertEqual({"enabled_in_tests": True, "max_findings": 5, "title_prefix": ""},
                         manifest().configure(values))
        self.assertEqual({"max_findings": 5}, values)

    def test_the_result_follows_the_declared_order(self):
        result = manifest().configure({"title_prefix": "a", "max_findings": 1, "enabled_in_tests": False})
        self.assertEqual(["enabled_in_tests", "max_findings", "title_prefix"], list(result))
        self.assertEqual(result, manifest().configure(result))

    def test_wrong_values_are_refused_without_conversion(self):
        for values in ({"enabled_in_tests": 1}, {"enabled_in_tests": "false"}, {"enabled_in_tests": None},
                       {"max_findings": True}, {"max_findings": "5"}, {"max_findings": 5.0},
                       {"max_findings": 2**53}, {"title_prefix": 5}, {"title_prefix": "\x00"},
                       {"unknown": 1}, {1: True}, {"unknown": 1, 2: 3}, None, [], [("max_findings", 5)]):
            with self.subTest(values=values), self.assertRaises(ValueError):
                manifest().configure(values)

    def test_errors_do_not_repeat_what_was_entered(self):
        for values in ({"max_findings": "entered-text"}, {"entered-text": 1}):
            with self.subTest(values=values), self.assertRaises(ValueError) as refused:
                manifest().configure(values)
            self.assertNotIn("entered-text", str(refused.exception))
            self.assertIn("max_findings", str(refused.exception))


class CatalogTests(unittest.TestCase):
    def test_manifests_are_sorted_and_found_by_key(self):
        first, second = manifest(key="example.a"), manifest(key="example.b")
        catalog = IntegrationCatalog(entry for entry in (second, first))
        self.assertEqual((first, second), catalog.all())
        self.assertEqual((first, second), catalog.all())
        self.assertIs(second, catalog.get("example.b"))
        self.assertIsNone(catalog.get("example.missing"))

    def test_an_empty_catalog(self):
        self.assertEqual((), IntegrationCatalog(()).all())

    def test_duplicate_keys_are_refused_even_for_another_version(self):
        with self.assertRaisesRegex(ValueError, "example.checks"):
            IntegrationCatalog((manifest(), manifest(version="2.0.0")))

    def test_only_manifests_are_accepted(self):
        with self.assertRaises(ValueError):
            IntegrationCatalog((manifest().as_dict(),))

    def test_the_source_list_can_change_without_effect(self):
        source = [manifest()]
        catalog = IntegrationCatalog(source)
        source.clear()
        self.assertEqual(1, len(catalog.all()))


class ImportTests(unittest.TestCase):
    def test_the_module_loads_without_the_platform(self):
        code = "import sys, octryx_plugins.integrations; sys.exit(any(n in sys.modules for n in ('app', 'yaml')))"
        self.assertEqual(0, subprocess.run([sys.executable, "-I", "-c", code], check=False).returncode)


if __name__ == "__main__":
    unittest.main()
