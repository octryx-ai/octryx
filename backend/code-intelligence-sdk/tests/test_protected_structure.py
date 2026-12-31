import unittest
from unittest.mock import patch

from octryx_code_intelligence import protected_structure
from octryx_code_intelligence.protected_structure import structure_count


class StructureCountTests(unittest.TestCase):
    def test_values_are_counted_per_format(self):
        cases = {
            "app.json": (b'{"a": {"b": "x", "c": 1}, "d": [true, null]}', 4),
            "repeated.json": (b'{"a": 1, "a": 2}', 2),
            "bom.json": (b'\xef\xbb\xbf{"a": 1}', 1),
            "app.toml": (b'a = 1\n[b]\nc = "x"\nd = [1, 2]\n', 4),
            "deploy/app.yaml": (b"db:\n  host: one\n  port: 2\nitems: [a, b]\n", 4),
            "APP.YML": (b"a: 1\r\nb: 2\r\n", 2),
            "app.ini": (b"[main]\na = 1\n; note\nb = 2\n", 2),
            "app.properties": (b"a.b=1\n# note\nc.d: 2\n", 2),
            "app.xml": (b'<root id="1"><a>x</a><b> </b><c k="v">y<d/>z</c></root>', 4),
        }
        for path, (data, expected) in cases.items():
            with self.subTest(path=path):
                self.assertEqual(structure_count(path, data), expected)

    def test_unsupported_and_malformed_files_have_no_count(self):
        cases = {
            "app.py": b"a = 1",
            "json": b'{"a": 1}',
            "scalar.json": b'"value"',
            "empty.json": b"{}",
            "open.json": b'{"a": 1',
            "deep.json": b"[" * 200_000,
            "open.toml": b"a = [",
            "open.yaml": b"a: [1, 2",
            "comment.yaml": b"# only\n",
            "bytes.yaml": b"a: \xff",
            "open.xml": b"<a><b>x</a>",
            "entity.xml": b'<!DOCTYPE a [<!ENTITY e "x">]><a>&e;</a>',
            "external.xml": b'<!DOCTYPE a [<!ENTITY e SYSTEM "file:///etc/hosts">]><a>&e;</a>',
        }
        for path, data in cases.items():
            with self.subTest(path=path):
                self.assertIsNone(structure_count(path, data))

    def test_unsafe_paths_and_types_have_no_count(self):
        paths = (None, 1, "", "/a.json", "../a.json", "a/../b.json", "a//b.json", "./a.json", "a\\b.json", "a\0.json")
        for path in paths:
            with self.subTest(path=path):
                self.assertIsNone(structure_count(path, b'{"a": 1}'))
        self.assertIsNone(structure_count("a.json", '{"a": 1}'))
        self.assertIsNone(structure_count("a.json", None))

    def test_oversized_files_are_not_read(self):
        with patch.object(protected_structure, "MAX_FILE_CHARS", 4):
            self.assertIsNone(structure_count("a.json", b'{"a": 1}'))


if __name__ == "__main__":
    unittest.main()
