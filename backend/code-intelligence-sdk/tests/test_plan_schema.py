"""A plan may state the schema of unqualified names per database. It is validated and never guessed."""

import json
import pickle
import unittest

from octryx_code_intelligence.sql_ddl import Identifier, Index, Relation, read_ddl
from octryx_code_intelligence.sql_manifest import MAX_PLAN_PATHS, load_sql_plan
from octryx_code_intelligence.sql_plan import SqlDatabase, SqlPlan
from octryx_code_intelligence.sql_scope import qualify_ddl

VALID = ("app", "App", "_app", "app_2", "app$x", "a" * 63)
INVALID_TEXT = (
    "", " ", " app", "app ", "app\n", "2app", "$user", "$app", "a.b", "a,b", "a, b", "a b", "a-b", "a;b", "a" * 64,
    '"app"', "'app'", "`app`", "[app]", "${schema}", ":schema", "sch\u00e9ma", "a\0",
    "default", "DEFAULT", "user", "current_user", "session_user", "current_role",
)  # fmt: skip
INVALID_TYPES = (1, True, b"app", ["app"], ("app",), {"name": "app"})
FILES = {"base.sql": "", "patch.sql": "", "current": "patch.sql"}
TABLE = "CREATE TABLE t (id int);\n"


def name(*parts):
    return tuple(Identifier(part, part) for part in parts)


def label(value):
    return ".".join(part.text for part in value)


def labels(text, default_schema="app", closed=None):
    items = qualify_ddl(text, read_ddl(text), closed=closed, default_schema=default_schema)
    return [label(item.table if isinstance(item, Index) else item.name) for item in items]


def document(**group):
    return json.dumps({"version": 1, "databases": [group]})


class DatabaseTests(unittest.TestCase):
    def test_the_schema_is_optional(self):
        self.assertIsNone(SqlDatabase(("base.sql",)).default_schema)
        self.assertEqual(SqlDatabase(("base.sql",)), SqlDatabase(("base.sql",), default_schema=None))

    def test_simple_identifiers_are_kept_as_written(self):
        for schema in VALID:
            with self.subTest(schema=schema):
                self.assertEqual(SqlDatabase(("base.sql",), default_schema=schema).default_schema, schema)

    def test_anything_else_is_rejected(self):
        for schema in (*INVALID_TEXT, *INVALID_TYPES):
            with self.subTest(schema=schema), self.assertRaises(ValueError):
                SqlDatabase(("base.sql",), default_schema=schema)

    def test_a_schema_does_not_replace_the_files(self):
        with self.assertRaises(ValueError):
            SqlDatabase(default_schema="app")

    def test_pointers_accept_the_same_schema(self):
        def load(**schema):
            return SqlDatabase.from_pointer(baseline=("base.sql",), pointer="current", files=FILES, **schema)

        self.assertEqual(load(default_schema="app"), SqlDatabase(("base.sql",), ("patch.sql",), "app"))
        self.assertIsNone(load().default_schema)
        with self.assertRaises(ValueError):
            load(default_schema="a.b")


class PlanTests(unittest.TestCase):
    PLAN = SqlPlan(
        (
            SqlDatabase(("one/base.sql",), ("one/1.sql",), default_schema="one"),
            SqlDatabase(("two/base.sql",), default_schema="two"),
            SqlDatabase(("three/base.sql",)),
        )
    )

    def test_every_file_has_the_schema_of_its_own_database(self):
        cases = {
            "one/base.sql": "one", "one/1.sql": "one", "two/base.sql": "two", "three/base.sql": None, "free.sql": None,
        }  # fmt: skip
        for plan in (self.PLAN, pickle.loads(pickle.dumps(self.PLAN))):
            for path, schema in cases.items():
                with self.subTest(path=path):
                    self.assertEqual(plan.default_schema(path), schema)


class ManifestTests(unittest.TestCase):
    def test_both_group_forms_accept_a_schema(self):
        for group in ({"baseline": ["base.sql"], "migrations": ["patch.sql"]}, {"pointer": "current"}):
            with self.subTest(group=group):
                plan = load_sql_plan(document(**group, default_schema="app"), FILES)
                self.assertEqual(plan.default_schema("patch.sql"), "app")
                self.assertIsNone(load_sql_plan(document(**group), FILES).default_schema("patch.sql"))

    def test_invalid_schemas_are_rejected_without_an_echo(self):
        values = (*INVALID_TEXT, None, 1, True, ["app"], {"name": "app"}, "secret-marker")
        for value in values:
            with self.subTest(value=value), self.assertRaises(ValueError) as caught:
                load_sql_plan(document(baseline=["base.sql"], default_schema=value), FILES)
            self.assertNotIn("marker", str(caught.exception))
            self.assertIsNone(caught.exception.__cause__)
            self.assertIsNone(caught.exception.__context__)

    def test_a_schema_needs_files_and_an_exact_key(self):
        for group in ({"default_schema": "app"}, {"baseline": ["base.sql"], "defaultSchema": "app"}):
            with self.subTest(group=group), self.assertRaises(ValueError):
                load_sql_plan(document(**group), FILES)

    def test_a_schema_does_not_count_as_a_path(self):
        paths = [f"{number}.sql" for number in range(MAX_PLAN_PATHS)]
        plan = load_sql_plan(document(baseline=paths, default_schema="app"), dict.fromkeys(paths, ""))
        self.assertEqual(plan.default_schema("0.sql"), "app")


class ScopeTests(unittest.TestCase):
    def test_no_schema_changes_nothing(self):
        for text in (TABLE, "RESET ALL;\n" + TABLE):
            with self.subTest(text=text):
                items, closed = list(read_ddl(text)), set()
                self.assertIs(next(qualify_ddl(text, items, closed=closed, default_schema=None)), items[0])
                self.assertEqual(closed, set())

    def test_every_unqualified_relation_name_is_completed(self):
        text = (
            "CREATE TABLE child (\n id int REFERENCES parent (id),\n KEY k (id)\n);\n"
            "ALTER TABLE child ADD FOREIGN KEY (id) REFERENCES parent (id);\n"
            "CREATE INDEX i ON child (id);\n"
        )
        relation, alter, index = qualify_ddl(text, read_ddl(text), default_schema="app")
        self.assertEqual([label(item.name) for item in (relation, alter)], ["app.child", "app.child"])
        self.assertEqual([label(key.target) for key in relation.foreign_keys], ["app.parent"])
        self.assertEqual([label(key.target) for key in alter.foreign_keys], ["app.parent"])
        self.assertEqual([label(item.table) for item in relation.indexes], ["app.child"])
        self.assertEqual((label(index.name), label(index.table)), ("i", "app.child"))

    def test_the_schema_is_compared_like_an_unquoted_name(self):
        item = next(qualify_ddl(TABLE, read_ddl(TABLE), default_schema="App"))
        self.assertEqual(item.name[0], Identifier("App", "app"))

    def test_like_sources_are_completed_like_foreign_key_targets(self):
        item = Relation("table", name("t"), 1, 1, like_sources=(name("source"), name("other", "source")))
        result = next(qualify_ddl(TABLE, [item], default_schema="app"))
        self.assertEqual([label(source) for source in result.like_sources], ["app.source", "other.source"])
        self.assertEqual([label(source) for source in item.like_sources], ["source", "other.source"])

    def test_like_sources_without_a_scope_are_closed(self):
        item = Relation("table", name("other", "t"), 2, 2, like_sources=(name("source"),))
        closed = set()
        result = next(qualify_ddl("RESET ALL;\n" + TABLE, [item], closed=closed, default_schema="app"))
        self.assertEqual(result.like_sources, item.like_sources)
        self.assertEqual(closed, {("source",)})

    def test_written_schemas_are_kept(self):
        text = "CREATE TABLE other.child (id int REFERENCES third.parent (id));\nCREATE INDEX i ON other.child (id);\n"
        self.assertEqual(list(qualify_ddl(text, read_ddl(text), default_schema="app")), list(read_ddl(text)))

    def test_temporary_relations_are_not_completed(self):
        self.assertEqual(labels("CREATE TEMP TABLE t (id int);\nCREATE TABLE u (id int);\n"), ["t", "app.u"])

    def test_an_explicit_path_overrides_the_schema(self):
        self.assertEqual(labels(TABLE + "SET search_path TO other;\n" + TABLE), ["app.t", "other.t"])
        self.assertEqual(labels("SET search_path TO other;\n" + TABLE), ["other.t"])

    def test_an_unknown_path_stays_closed(self):
        for statement in (
            "RESET search_path;",
            "RESET ALL;",
            "DISCARD ALL;",
            "SET search_path TO a, b;",
            "SET search_path TO DEFAULT;",
            "SET search_path TO other",
            "SET LOCAL search_path TO other;",
            "SET SCHEMA 'other';",
            "SELECT set_config('search_path', '', false);",
            "\\connect other",
        ):
            for prefix in ("", "SET search_path TO other;\n"):
                with self.subTest(statement=statement, prefix=prefix):
                    closed = set()
                    self.assertEqual(labels(f"{prefix}{statement}\n" + TABLE, closed=closed), ["t"])
                    self.assertEqual(closed, {("t",)})

    def test_an_explicit_path_opens_a_closed_scope_again(self):
        self.assertEqual(labels("RESET ALL;\n" + TABLE + "SET search_path TO other;\n" + TABLE), ["t", "other.t"])

    def test_a_line_shared_with_a_change_has_no_schema(self):
        self.assertEqual(labels("CREATE TABLE a (id int); SET search_path TO other;\n" + TABLE), ["a", "other.t"])

    def test_unrelated_statements_keep_the_schema(self):
        self.assertEqual(labels("SET statement_timeout = 0;\nCOMMIT;\n" + TABLE), ["app.t"])

    def test_completed_names_are_not_closed(self):
        closed = set()
        labels(TABLE, closed=closed)
        self.assertEqual(closed, set())

    def test_the_schema_is_not_dialect_evidence(self):
        calls = []
        for text in (TABLE, "SET search_path TO other;\n" + TABLE):
            list(qualify_ddl(text, read_ddl(text), on_schema=lambda: calls.append(1), default_schema="app"))
        self.assertEqual(calls, [1])

    def test_invalid_schemas_are_rejected(self):
        for schema in (*INVALID_TEXT, *INVALID_TYPES):
            with self.subTest(schema=schema), self.assertRaises(ValueError):
                list(qualify_ddl(TABLE, read_ddl(TABLE), default_schema=schema))


if __name__ == "__main__":
    unittest.main()
