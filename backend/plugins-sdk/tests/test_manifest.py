"""The manifest contract, checked on decoded data with the standard library only."""

import copy
import subprocess
import sys
import unittest

from octryx_plugins.events_version import VERSION_KEY, accepted_versions, stamp, stored_version
from octryx_plugins.manifest import API_VERSION, Manifest, ManifestError, McpServer
from octryx_plugins.manifest_parse import parse_manifest
from octryx_plugins.manifest_triggers import RESERVED_DATA_KEYS


def _raw(**contributes):
    return {
        "apiVersion": API_VERSION, "id": "acme.release-notes", "name": "Release notes", "version": "1.2.3",
        "publisher": "Acme",
        "contributes": contributes or {"skills": ["skills/notes"]},
    }


def _server(**changes):
    return {"name": "notes", "url": "https://mcp.example.com/mcp", "tools": ["list_notes"], **changes}


class ManifestTests(unittest.TestCase):
    def codes(self, raw):
        with self.assertRaises(ManifestError) as refused:
            parse_manifest(raw)
        for issue in refused.exception.issues:
            self.assertEqual({"code", "message", "path"}, set(issue))
        return [issue["code"] for issue in refused.exception.issues]

    def assert_invalid(self, raw, path):
        with self.assertRaises(ManifestError) as refused:
            parse_manifest(raw)
        self.assertIn(("manifest_field_invalid", path),
                      [(issue["code"], issue["path"]) for issue in refused.exception.issues])

    def test_complete_manifest(self):
        raw = _raw(
            skills=["skills/notes/", "skills/notes"], mcp_servers=[_server()],
            ui={"bundle": "ui/dist", "methods": ["settings.get", "notes.list_notes"],
                "tabs": [{"id": "notes", True: "run"}]},
            triggers=[{"type": "note.created", "subject_kind": "note", "fields": ["b", "a"],
                       "schema_version": 2, "accepts": [1, 2]}])
        raw["permissions"] = {"connections": ["jira"], "writes": ["jira"], "egress": ["*.example.com"]}
        before = copy.deepcopy(raw)
        manifest = parse_manifest(raw)
        self.assertEqual(before, raw)
        self.assertIsInstance(manifest, Manifest)
        self.assertIsInstance(manifest.mcp_servers[0], McpServer)
        self.assertEqual("mcp.example.com", manifest.mcp_servers[0].host)
        contributes = manifest.as_dict()["contributes"]
        self.assertEqual(["skills/notes"], contributes["skills"])
        self.assertEqual([{"id": "notes", "title": "notes", "where": "run", "entry": "index.html"}],
                         contributes["ui"]["tabs"])
        self.assertEqual([{"type": "note.created", "title": "note.created", "subject_kind": "note",
                           "fields": ["a", "b"], "schema_version": 2, "accepts": [1]}], contributes["triggers"])

    def test_every_issue_is_reported(self):
        raw = _raw(skills=["../outside"])
        raw.update(id="Acme", version="one", extra=1)
        self.assertEqual(["manifest_unknown_key", "manifest_id_invalid", "manifest_version_invalid",
                          "manifest_path_invalid", "manifest_empty"], self.codes(raw))

    def test_cross_checks(self):
        raw = _raw(mcp_servers=[_server()], sources=[{"key": "notes", "server": "notes"}],
                   ui={"methods": ["other.tool"]})
        raw["permissions"] = {"writes": ["jira"]}
        self.assertEqual(["manifest_egress_missing", "manifest_ui_method_unknown", "manifest_source_server_unknown",
                          "manifest_write_without_connection"], self.codes(raw))

    def test_root_must_be_a_mapping(self):
        for raw in (None, [], "id: text", 3):
            with self.subTest(raw=raw):
                self.assertEqual(["manifest_yaml_invalid"], self.codes(raw))

    def test_keys_of_mixed_types_are_issues(self):
        raw = _raw(triggers=[{"type": "note.created", "subject_kind": "note", 1: "a", None: "b", "x": "c"}])
        raw.update({1: "a", None: "c", "x": "d"})
        self.assertEqual({"manifest_unknown_key"}, set(self.codes(raw)))

    def test_malformed_server_url_is_an_issue(self):
        for url in ("https://[broken", "https://[::1", {"a": 1}, ["https://mcp.example.com"]):
            with self.subTest(url=url):
                self.assertEqual(["manifest_mcp_url_invalid"], self.codes(_raw(mcp_servers=[_server(url=url)])))

    def test_sections_of_the_wrong_type(self):
        for key in ("skills", "workflows", "roles", "mcp_servers", "server", "ui", "sources", "triggers"):
            with self.subTest(key=key):
                self.assert_invalid(_raw(**{key: "text"}), f"contributes.{key}")
        for key in ("contributes", "permissions"):
            with self.subTest(key=key):
                self.assert_invalid({**_raw(), key: ["text"]}, key)

    def test_nested_values_where_text_belongs(self):
        nested = {"a": 1}
        image = "registry.example.com/notes@sha256:" + "a" * 64
        cases = {
            "contributes.mcp_servers[0].description": {"mcp_servers": [_server(description=nested)]},
            "contributes.mcp_servers[0].tools[0]": {"mcp_servers": [_server(tools=[nested])]},
            "contributes.server.tools[0]": {"server": {"image": image, "tools": [[1]]}},
            "contributes.server.port": {"server": {"image": image, "port": nested}},
            "contributes.server.resources": {"server": {"image": image, "resources": "large"}},
            "contributes.ui.phone[0].title": {"ui": {"bundle": "ui", "phone": [{"id": "a", "title": nested}]}},
            "contributes.ui.phone[0].entry": {"ui": {"bundle": "ui", "phone": [{"id": "a", "entry": [1]}]}},
            "contributes.ui.phone[0].area": {"ui": {"bundle": "ui", "phone": [{"id": "a", "area": nested}]}},
            "contributes.triggers[0].title": {
                "triggers": [{"type": "note.created", "subject_kind": "note", "title": nested}]},
        }
        for path, contributes in cases.items():
            with self.subTest(path=path):
                self.assert_invalid(_raw(**contributes), path)

    def test_trigger_refusals(self):
        base = {"type": "note.created", "subject_kind": "note"}
        cases = (({"fields": [["a"]]}, "manifest_trigger_fields_invalid"),
                 ({"fields": [sorted(RESERVED_DATA_KEYS)[0]]}, "manifest_trigger_field_reserved"),
                 ({"schema_version": True}, "manifest_trigger_version_invalid"),
                 ({"accepts": [[1]]}, "manifest_trigger_version_invalid"),
                 ({"type": ["a"]}, "manifest_trigger_type_invalid"),
                 ({"subject_kind": {"a": 1}}, "manifest_trigger_subject_invalid"))
        for change, code in cases:
            with self.subTest(change=change):
                self.assertIn(code, self.codes(_raw(triggers=[{**base, **change}])))
        self.assertIn("manifest_trigger_duplicate", self.codes(_raw(triggers=[base, base])))

    def test_versions(self):
        self.assertEqual({1}, accepted_versions({}))
        self.assertEqual({1, 3}, accepted_versions({"schema_version": 3, "accepts": [1]}))
        self.assertEqual({}, stamp(1))
        self.assertEqual({VERSION_KEY: 3}, stamp(3))
        self.assertEqual([3, 1, 1], [stored_version(data) for data in ({VERSION_KEY: 3}, {}, None)])

    def test_needs_neither_host_nor_yaml(self):
        code = ("import sys, octryx_plugins.manifest_parse; "
                "sys.exit(any(name.split('.')[0] in ('app', 'yaml') for name in sys.modules))")
        self.assertEqual(0, subprocess.run([sys.executable, "-I", "-c", code], check=False).returncode)


if __name__ == "__main__":
    unittest.main()
