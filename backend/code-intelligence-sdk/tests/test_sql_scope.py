"""Unqualified SQL names are completed only under a static, single-schema search path."""

import unittest

from octryx_code_intelligence.sql_ddl import Identifier, Index, Relation, read_ddl
from octryx_code_intelligence.sql_scope import qualify_ddl

SET = "SET search_path TO app;\n"


def label(name):
    return ".".join(part.text for part in name)


def qualified(text):
    return list(qualify_ddl(text, read_ddl(text)))


def name_after(text, table="t"):
    """Return the name of a table declared on the line after ``text``, independently of the reader."""
    line = text.count("\n") + 1
    item = Relation("table", (Identifier(table, table.casefold()),), line, line)
    return label(next(qualify_ddl(f"{text}CREATE TABLE {table} (id int);\n", [item])).name)


def name_at(text, line):
    item = Relation("table", (Identifier("t", "t"),), line, line)
    return label(next(qualify_ddl(text, [item])).name)


class QualifiedNameTests(unittest.TestCase):
    def test_every_relation_name_is_completed(self):
        relation, alter, index = qualified(
            SET + "CREATE TABLE child (\n id int REFERENCES parent (id),\n KEY k (id)\n);\n"
            "ALTER TABLE child ADD FOREIGN KEY (id) REFERENCES parent (id);\n"
            "CREATE INDEX i ON child (id);\n"
        )
        self.assertEqual((label(relation.name), relation.start, relation.end), ("app.child", 2, 5))
        self.assertEqual([label(key.target) for key in relation.foreign_keys], ["app.parent"])
        self.assertEqual([(label(i.name), label(i.table)) for i in relation.indexes], [("k", "app.child")])
        self.assertEqual((alter.kind, label(alter.name)), ("alter", "app.child"))
        self.assertEqual([label(key.target) for key in alter.foreign_keys], ["app.parent"])
        self.assertIsInstance(index, Index)
        self.assertEqual((label(index.name), label(index.table)), ("i", "app.child"))

    def test_written_schemas_are_kept(self):
        relation, index = qualified(
            SET + "CREATE TABLE other.child (id int REFERENCES third.parent (id));\n"
            "CREATE INDEX i ON other.child (id);\n"
        )
        self.assertEqual(label(relation.name), "other.child")
        self.assertEqual(label(relation.foreign_keys[0].target), "third.parent")
        self.assertEqual(label(index.table), "other.child")

    def test_items_are_not_modified(self):
        text = SET + "CREATE TABLE t (id int REFERENCES p (id));\n"
        items = list(read_ddl(text))
        result = list(qualify_ddl(text, items))
        self.assertEqual(label(result[0].name), "app.t")
        self.assertEqual((label(items[0].name), label(items[0].foreign_keys[0].target)), ("t", "p"))

    def test_text_without_a_search_path_passes_through(self):
        text = "CREATE TABLE t (id int);\n"
        items = list(read_ddl(text))
        self.assertIs(next(qualify_ddl(text, items)), items[0])

    def test_temporary_relations_are_not_completed(self):
        for statement in (
            "CREATE TEMP TABLE t (id int);\n",
            "CREATE LOCAL TEMPORARY TABLE IF NOT EXISTS t (id int);\n",
            "SELECT 1 AS id INTO TEMP t;\n",
        ):
            with self.subTest(statement=statement):
                self.assertEqual(name_after(SET + statement), "t")
                self.assertEqual(name_after(SET + statement, "u"), "app.u")


class AssignmentTests(unittest.TestCase):
    def test_static_single_schemas(self):
        for statement, expected in {
            "SET search_path TO app;": "app.t",
            "set SEARCH_PATH=app;": "app.t",
            "SET SESSION search_path = app;": "app.t",
            "SET search_path TO 'app';": "app.t",
            'SET search_path TO "My App";': "My App.t",
            "SET /* why */ search_path -- note\n TO app;": "app.t",
        }.items():
            with self.subTest(statement=statement):
                self.assertEqual(name_after(statement + "\n"), expected)

    def test_quoted_schemas_keep_their_case(self):
        item = qualified('SET search_path TO "App";\nCREATE TABLE t (id int);\n')[0]
        self.assertEqual(item.name[0], Identifier("App", '"App"'))

    def test_other_assignments_close_the_scope(self):
        for statement in (
            "SET search_path TO a, b;",
            "SET search_path TO DEFAULT;",
            'SET search_path TO "$user";',
            "SET search_path TO '$user';",
            "SET search_path TO '';",
            "SET search_path TO 'a, b';",
            "SET search_path TO :schema;",
            "SET search_path TO ${schema};",
            "SET search_path TO {{ schema }};",
            "SET search_path TO other",
            "SET LOCAL search_path TO other;",
            "SET SCHEMA 'other';",
            "RESET search_path;",
            "RESET ALL;",
            "DISCARD ALL;",
            "ROLLBACK;",
            "ROLLBACK TO SAVEPOINT s;",
            "ABORT;",
            "SELECT pg_catalog.set_config('search_path', '', false);",
            "SELECT set_config(name, value, false) FROM settings;",
            "DO $$ BEGIN SET search_path TO other; END $$;",
            "DO $$ BEGIN EXECUTE 'SET SCHEMA ''other'''; END $$;",
            "\\connect other",
            "\\i other.sql",
            "SELECT 1 \\gexec",
            "/* /* */",
        ):
            with self.subTest(statement=statement):
                self.assertEqual(name_after(f"{SET}{statement}\n"), "t")

    def test_unrelated_statements_keep_the_scope(self):
        for statement in (
            "SET statement_timeout = 0;",
            "RESET statement_timeout;",
            "SELECT set_config('app.mode', 'x', false);",
            "SELECT set_config( 'app.mode', 'x', false);",
            "ALTER ROLE worker SET search_path TO other;",
            "ALTER TABLE x SET SCHEMA other;",
            "CREATE FUNCTION f() RETURNS int LANGUAGE sql SET search_path = other AS $$ SELECT 1; $$;",
            "CREATE FUNCTION f() RETURNS void LANGUAGE plpgsql AS $x$ BEGIN SET search_path TO other; END $x$;",
            "COMMENT ON TABLE x IS 'search_path';",
            "DO $$ BEGIN PERFORM 1; END $$;",
            "\\echo search_path",
            "COMMIT;",
        ):
            with self.subTest(statement=statement):
                self.assertEqual(name_after(f"{SET}{statement}\n"), "app.t")

    def test_a_later_assignment_replaces_the_scope(self):
        self.assertEqual(name_after(SET + "SET search_path TO other;\n"), "other.t")
        self.assertEqual(name_after(SET + "RESET ALL;\nSET search_path TO other;\n"), "other.t")

    def test_assignments_in_transactions(self):
        self.assertEqual(name_after("BEGIN;\n" + SET + "COMMIT;\n"), "app.t")
        self.assertEqual(name_after("BEGIN;\n" + SET + "ROLLBACK;\n"), "t")


class IgnoredTextTests(unittest.TestCase):
    def test_hidden_assignments_do_not_count(self):
        hidden = "SET search_path TO other;"
        for text in (
            f"-- {hidden}\n",
            f"/* {hidden} */\n",
            f"/* /* nested */ {hidden} */\n",
            f"COMMENT ON TABLE x IS '; {hidden}';\n",
            f"COMMENT ON TABLE x IS E'it\\'s; {hidden} ';\n",
            f'COMMENT ON TABLE "; {hidden}" IS NULL;\n',
            f"CREATE FUNCTION f() RETURNS void AS $a$; {hidden} $$ {hidden} $a$ LANGUAGE sql;\n",
            f"COPY x (note) FROM stdin;\nit's\n{hidden}\n\\.\n",
        ):
            with self.subTest(text=text):
                self.assertEqual(name_after(text), "t")
                self.assertEqual(name_after(SET + text), "app.t")

    def test_an_unclosed_assignment_does_not_count(self):
        self.assertEqual(name_after("SET search_path TO app\n"), "t")


class LineTests(unittest.TestCase):
    def test_only_later_lines_are_covered(self):
        self.assertEqual([name_at("\n" + SET, line) for line in (1, 2, 3)], ["t", "t", "app.t"])

    def test_a_shared_line_uses_neither_scope(self):
        shared = "CREATE TABLE a (id int); SET search_path TO other; CREATE TABLE b (id int);\n"
        text = SET + shared + "CREATE TABLE c (id int);\n"
        self.assertEqual([label(item.name) for item in qualified(text)], ["a", "b", "other.c"])

    def test_several_assignments_on_one_line(self):
        text = "SET search_path TO a; SET search_path TO b;\n"
        self.assertEqual([name_at(text, line) for line in (1, 2)], ["t", "b.t"])

    def test_every_line_of_a_long_assignment_is_shared(self):
        text = SET + "SET search_path\nTO other;\n"
        self.assertEqual([name_at(text, line) for line in (2, 3, 4)], ["t", "t", "other.t"])

    def test_block_lines_use_the_surrounding_scope(self):
        text = SET + "DO $$\nBEGIN\n CREATE TABLE t (id int);\nEND $$;\n"
        self.assertEqual(name_at(text, 4), "app.t")

    def test_a_block_that_changes_the_path_has_no_scope(self):
        text = SET + "DO $$\nBEGIN\n SET search_path TO other;\n CREATE TABLE t (id int);\nEND $$;\n"
        self.assertEqual([name_at(text, line) for line in (5, 7)], ["t", "t"])

    def test_elements_of_a_new_schema_are_not_completed(self):
        text = SET + "CREATE SCHEMA other\n CREATE TABLE t (id int);\n"
        self.assertEqual([name_at(text, line) for line in (3, 4)], ["t", "app.t"])

    def test_item_order_does_not_matter(self):
        text = SET + "SELECT 1;\nSET search_path TO other;\nSELECT 1;\n"
        items = [Relation("table", (Identifier("t", "t"),), line, line) for line in (4, 2)]
        self.assertEqual([label(item.name) for item in qualify_ddl(text, items)], ["other.t", "app.t"])


if __name__ == "__main__":
    unittest.main()
