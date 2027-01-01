"""The versioned external configuration is strict, bounded and never echoed in errors."""

import json
import unittest
from dataclasses import FrozenInstanceError

from octryx_code_intelligence.external_manifest import (
    MAX_CONFIG_CHARS,
    MAX_PROFILE_ENTRIES,
    MAX_PROFILES,
    MAX_SCHEMAS,
    ExternalConfig,
    load_external_config,
)
from octryx_code_intelligence.external_schema import SchemaBinding
from octryx_code_intelligence.runtime_profile import RuntimeProfile

MOUNT = {"name": "data", "mountPath": "/data", "subPath": "seed", "readOnly": True}


def schema(**fields):
    return {"source": "common", "anchor": "a.sql", "dialect": "sqlserver", **fields}


def profile(**fields):
    return {"name": "dev", "roots": {}, "mounts": [], "volumes": {}, **fields}


def document(**fields):
    return json.dumps({"version": 1, **fields})


def without(item, key):
    return {name: value for name, value in item.items() if name != key}


class LoadTests(unittest.TestCase):
    def test_both_lists_are_optional(self):
        for text in (document(), document(schemas=[]), document(profiles=[]), "\ufeff" + document()):
            with self.subTest(text=text):
                self.assertEqual(load_external_config(text), ExternalConfig())

    def test_schemas_keep_their_order(self):
        other = schema(source="Shared_2-x", anchor="db/b.SQL", dialect="postgres")
        config = load_external_config(document(schemas=[schema(), other]))
        expected = (SchemaBinding("common", "a.sql", "sqlserver"), SchemaBinding("Shared_2-x", "db/b.SQL", "postgres"))
        self.assertEqual(config.schemas, expected)
        self.assertEqual(config.profiles, ())

    def test_sources_may_share_an_anchor(self):
        config = load_external_config(document(schemas=[schema(), schema(source="other")]))
        self.assertEqual([item.anchor for item in config.schemas], ["a.sql", "a.sql"])

    def test_profiles_provide_bindings(self):
        full = profile(roots={"/opt/app": "app"}, mounts=[MOUNT], volumes={"data": "files"})
        config = load_external_config(document(profiles=[full, profile(name="test")]))
        self.assertEqual([item.name for item in config.profiles], ["dev", "test"])
        self.assertEqual(config.profiles[0].bindings(), {"/opt/app": "app", "/data": "files/seed"})
        self.assertEqual(config.profiles[1].bindings(), {})


class RejectionTests(unittest.TestCase):
    def assert_rejected(self, text, message=""):
        with self.assertRaisesRegex(ValueError, message) as caught:
            load_external_config(text)
        self.assertIs(type(caught.exception), ValueError)
        return caught.exception

    def test_unreadable_documents(self):
        for text in ("", "{", "[]", "null", "1", document() + "x", "[" * 200_000, None, b"{}", {}):
            with self.subTest(text=str(text)[:20]):
                self.assert_rejected(text)

    def test_duplicate_keys_at_any_level(self):
        texts = (
            '{"version":1,"version":1}',
            '{"version":1,"schemas":[{"source":"a","source":"a","anchor":"a.sql","dialect":"postgres"}]}',
            '{"version":1,"profiles":[{"name":"a","roots":{"/x":"a","/x":"a"},"mounts":[],"volumes":{}}]}',
        )
        for text in texts:
            with self.subTest(text=text):
                self.assert_rejected(text, "duplicate keys")

    def test_only_the_integer_version_one(self):
        for version in (True, 1.0, "1", None, 0, 2, [1]):
            with self.subTest(version=version):
                self.assert_rejected(document(version=version), "version")
        self.assert_rejected('{"schemas":[]}')

    def test_unknown_document_fields(self):
        self.assert_rejected(document(sources={}), "field")

    def test_lists_must_contain_objects(self):
        for key in ("schemas", "profiles"):
            for value in (None, {}, "x", [None], ["x"], [[]], [{}]):
                with self.subTest(key=key, value=value):
                    self.assert_rejected(document(**{key: value}))

    def test_malformed_schemas(self):
        items = [without(schema(), key) for key in schema()]
        items += [schema(ddl="CREATE TABLE t (id int)")]
        items += [schema(source=value) for value in (None, 1, [], "", "a/b", "..", "a b", "a\n", "\u00e4", "a" * 65)]
        items += [schema(anchor=value) for value in (None, 1, [], "", "/a.sql", "../a.sql", "x/./a.sql", "a.txt")]
        items += [schema(dialect=value) for value in (None, 1, [], "", "Postgres", "mysql")]
        for item in items:
            with self.subTest(item=item):
                self.assert_rejected(document(schemas=[item]))

    def test_malformed_profiles(self):
        items = [without(profile(), key) for key in profile()]
        items += [profile(url="x")]
        items += [profile(name=value) for value in (None, 1, [], "", " ", " dev", "a\nb", "a" * 129)]
        items += [profile(roots=value) for value in (None, [], {"/x": 1}, {"x": "a"}, {"/x": "../a"})]
        items += [profile(volumes=value) for value in (None, [], {"data": 1}, {"data": None})]
        items += [profile(mounts=value) for value in (None, {}, [None], ["data"], [[]])]
        for item in items:
            with self.subTest(item=item):
                self.assert_rejected(document(profiles=[item]))

    def test_malformed_mounts(self):
        mounts = (
            without(MOUNT, "name"),
            without(MOUNT, "mountPath"),
            {**MOUNT, "name": "other"},
            {**MOUNT, "name": 1},
            {**MOUNT, "mountPath": "data"},
            {**MOUNT, "subPath": None},
            {**MOUNT, "readOnly": "true"},
            {**MOUNT, "readOnly": 1},
            {**MOUNT, "mountPropagation": []},
            {**MOUNT, "subPathExpr": "x"},
            {**MOUNT, "extra": 1},
        )
        for mount in mounts:
            with self.subTest(mount=mount):
                self.assert_rejected(document(profiles=[profile(mounts=[mount], volumes={"data": "files"})]))

    def test_names_are_unique(self):
        self.assert_rejected(document(schemas=[schema(), schema(anchor="b.sql", dialect="postgres")]), "unique")
        self.assert_rejected(document(profiles=[profile(), profile(roots={"/x": "x"})]), "unique")

    def test_errors_do_not_contain_or_chain_supplied_data(self):
        texts = (
            '{"marker":',
            '{"marker":1,"marker":1}',
            document(marker=1),
            document(version="marker"),
            document(schemas=[schema(marker=1)]),
            document(schemas=[schema(source="marker/")]),
            document(schemas=[schema(anchor="marker")]),
            document(schemas=[schema(dialect="marker")]),
            document(schemas=[schema(source="marker"), schema(source="marker")]),
            document(profiles=[profile(marker=1)]),
            document(profiles=[profile(name="marker\n")]),
            document(profiles=[profile(roots={"marker": "marker"})]),
            document(profiles=[profile(mounts=[{**MOUNT, "name": "marker"}])]),
            document(profiles=[profile(name="marker"), profile(name="marker")]),
        )
        for text in texts:
            with self.subTest(text=text):
                error = self.assert_rejected(text)
                self.assertNotIn("marker", str(error))
                self.assertIsNone(error.__cause__)
                self.assertIsNone(error.__context__)


class ConstructorTests(unittest.TestCase):
    def test_config_is_frozen(self):
        with self.assertRaises(FrozenInstanceError):
            ExternalConfig().schemas = ()

    def test_only_tuples_of_the_declared_types(self):
        binding, runtime = SchemaBinding("common", "a.sql", "postgres"), RuntimeProfile("dev", {})
        self.assertEqual(ExternalConfig((binding,), (runtime,)).schemas, (binding,))
        for value in (None, [], [binding], (schema(),), (runtime,), (None,)):
            with self.subTest(schemas=value), self.assertRaises(ValueError):
                ExternalConfig(schemas=value)
        for value in (None, [], [runtime], (profile(),), (binding,), (None,)):
            with self.subTest(profiles=value), self.assertRaises(ValueError):
                ExternalConfig(profiles=value)

    def test_direct_values_are_checked(self):
        for fields in (("a/b", "a.sql", "postgres"), ("a", "/a.sql", "postgres"), ("a", "a.sql", "mysql")):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                ExternalConfig((SchemaBinding(*fields),))
        for fields in (("", {}), ("dev", {"x": "a"}), ("dev", {}, (MOUNT,), {})):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                ExternalConfig(profiles=(RuntimeProfile(*fields),))

    def test_direct_names_are_unique(self):
        binding, runtime = SchemaBinding("common", "a.sql", "postgres"), RuntimeProfile("dev", {})
        for fields in ({"schemas": (binding, binding)}, {"profiles": (runtime, runtime)}):
            with self.subTest(fields=tuple(fields)), self.assertRaisesRegex(ValueError, "unique"):
                ExternalConfig(**fields)


class LimitTests(unittest.TestCase):
    def assert_limit(self, accepted, rejected):
        self.assertIsInstance(load_external_config(accepted), ExternalConfig)
        with self.assertRaisesRegex(ValueError, "too (large|many)"):
            load_external_config(rejected)

    def test_document_size(self):
        self.assert_limit(document().ljust(MAX_CONFIG_CHARS), document().ljust(MAX_CONFIG_CHARS + 1))

    def test_schema_count(self):
        items = [schema(source=f"s{number}") for number in range(MAX_SCHEMAS + 1)]
        self.assert_limit(document(schemas=items[:-1]), document(schemas=items))

    def test_profile_count(self):
        items = [profile(name=f"p{number}") for number in range(MAX_PROFILES + 1)]
        self.assert_limit(document(profiles=items[:-1]), document(profiles=items))

    def test_entry_count_spans_all_profiles(self):
        from octryx_code_intelligence.runtime_profile import MAX_BINDINGS

        groups = [profile(name=f"p{i}", roots={f"/r{n}": "" for n in range(min(MAX_BINDINGS, MAX_PROFILE_ENTRIES - i))})
                  for i in range(0, MAX_PROFILE_ENTRIES, MAX_BINDINGS)]
        self.assert_limit(document(profiles=groups), document(profiles=[*groups, profile(roots={"/extra": ""})]))


if __name__ == "__main__":
    unittest.main()
