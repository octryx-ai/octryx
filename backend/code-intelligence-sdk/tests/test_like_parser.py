"""CREATE TABLE ... (LIKE source) keeps the written source names; every other use of LIKE is ignored."""

import unittest

from octryx_code_intelligence.sql_ddl import Identifier, Relation, read_ddl


def relation(text):
    (item,) = read_ddl(text)
    return item


def sources(text):
    return [".".join(part.text for part in name) for name in relation(text).like_sources]


def block(statements):
    return f"DO $do$ BEGIN {statements} END; $do$;"


class LikeSourceTests(unittest.TestCase):
    def test_default_is_an_empty_tuple(self):
        self.assertEqual(Relation("table", (Identifier("t", "t"),), 1, 1).like_sources, ())
        self.assertEqual(relation("CREATE TABLE a (id int);").like_sources, ())

    def test_options(self):
        for options in (
            "",
            "INCLUDING ALL",
            "including defaults including constraints",
            "INCLUDING ALL EXCLUDING INDEXES EXCLUDING IDENTITY",
            "EXCLUDING COMMENTS",
            "INCLUDING COMPRESSION INCLUDING GENERATED INCLUDING STATISTICS INCLUDING STORAGE",
            "/* note */ INCLUDING -- all\n ALL",
        ):
            with self.subTest(options=options):
                self.assertEqual(sources(f"CREATE TABLE app.a (LIKE app.parent {options});"), ["app.parent"])

    def test_table_modifiers(self):
        for modifiers in ("", "TEMP", "LOCAL TEMPORARY", "UNLOGGED"):
            with self.subTest(modifiers=modifiers):
                text = f"CREATE {modifiers} TABLE IF NOT EXISTS a (LIKE b INCLUDING ALL) PARTITION BY LIST (id);"
                self.assertEqual(sources(text), ["b"])

    def test_multiple_clauses_keep_their_order_beside_columns_and_keys(self):
        item = relation(
            "CREATE TABLE app.a (\n"
            "  LIKE app.second INCLUDING ALL EXCLUDING INDEXES,\n"
            "  id int,\n"
            "  LIKE first,\n"
            "  owner_id int REFERENCES app.owner (id),\n"
            "  tags int[3]\n"
            ");"
        )
        names = [tuple(part.key for part in name) for name in item.like_sources]
        self.assertEqual(names, [("app", "second"), ("first",)])
        self.assertIsInstance(item.like_sources, tuple)
        self.assertEqual([(column.name.text, column.start) for column in item.columns],
                         [("id", 3), ("owner_id", 5), ("tags", 6)])  # fmt: skip
        self.assertEqual([key.line for key in item.foreign_keys], [5])
        self.assertEqual((item.start, item.end), (1, 7))

    def test_names_keep_their_text_and_comparison_key(self):
        item = relation('CREATE TABLE a (LIKE App."Parent.Item" INCLUDING ALL, LIKE "like");')
        self.assertEqual(
            item.like_sources,
            ((Identifier("App", "app"), Identifier("Parent.Item", '"Parent.Item"')), (Identifier("like", "like"),)),
        )

    def test_literal_statements_of_do_blocks(self):
        self.assertEqual(sources(block("CREATE TABLE a (LIKE app.parent INCLUDING ALL);")), ["app.parent"])


class StaticExecuteTests(unittest.TestCase):
    def test_static_literal(self):
        item = relation(
            "DO $$\nBEGIN\n"
            "  EXECUTE '\n"
            "    CREATE TABLE app.a (\n"
            "      LIKE app.parent INCLUDING ALL EXCLUDING INDEXES,\n"
            "      LIKE \"Other\",\n"
            "      state text DEFAULT ''new''\n"
            "    )';\n"
            "END $$;\n"
        )
        self.assertEqual([[part.text for part in name] for name in item.like_sources], [["app", "parent"], ["Other"]])
        self.assertEqual((item.start, item.end), (4, 8))
        self.assertEqual([column.name.text for column in item.columns], ["state"])

    def test_dynamic_statements_are_not_read(self):
        for argument in (
            "'CREATE TABLE a (LIKE ' || parent || ' INCLUDING ALL)'",
            "format('CREATE TABLE a (LIKE %I INCLUDING ALL)', parent)",
            "'CREATE TABLE a (LIKE $1 INCLUDING ALL)' USING parent",
        ):
            with self.subTest(argument=argument):
                self.assertEqual(list(read_ddl(block(f"EXECUTE {argument};"))), [])

    def test_placeholders_are_not_sources(self):
        for source in ("%I", "%I.parent", "app.%I", "parent_%s"):
            with self.subTest(source=source):
                self.assertEqual(sources(block(f"EXECUTE 'CREATE TABLE a (LIKE {source} INCLUDING ALL)';")), [])


class RejectedSourceTests(unittest.TestCase):
    def test_like_expressions(self):
        for body in (
            "name text CHECK (name LIKE other)",
            "name text, CHECK (name LIKE other)",
            "name text, CONSTRAINT c CHECK (name NOT LIKE 'a%')",
            "name text, matches boolean GENERATED ALWAYS AS (name LIKE other) STORED",
            "name text DEFAULT 'LIKE parent INCLUDING ALL'",
            '"like" text',
        ):
            with self.subTest(body=body):
                self.assertEqual(sources(f"CREATE TABLE a ({body});"), [])
        self.assertEqual(sources("CREATE TABLE a AS SELECT * FROM b WHERE (name LIKE other);"), [])

    def test_malformed_clauses(self):
        for clause in (
            "LIKE",
            "LIKE 'parent'",
            "LIKE (parent)",
            "LIKE parent INCLUDING",
            "LIKE parent ALL",
            "LIKE parent INCLUDING PROPERTIES",
            'LIKE parent INCLUDING "all"',
            "LIKE parent INCLUDING ALL NOT NULL",
            "LIKE parent.",
            "LIKE a.b.c.d",
            "LIKE varchar(10)",
        ):
            with self.subTest(clause=clause):
                self.assertEqual(sources(f"CREATE TABLE a ({clause});"), [])

    def test_one_malformed_clause_rejects_all_sources_but_no_columns(self):
        item = relation("CREATE TABLE a (LIKE b INCLUDING ALL, LIKE c INCLUDING PROPERTIES, id int);")
        self.assertEqual(item.like_sources, ())
        self.assertEqual([column.name.text for column in item.columns], ["id"])

    def test_unclosed_body(self):
        self.assertEqual(sources("CREATE TABLE a (LIKE b INCLUDING ALL"), [])

    def test_other_dialects(self):
        for text in (
            "CREATE TABLE a LIKE b;",
            "CREATE TABLE a (LIKE `b`);",
            "CREATE TABLE a (LIKE [b]);",
            "CREATE TABLE `a` (LIKE b);",
            "CREATE TEMPORARY TABLE `a` (LIKE b);",
            "CREATE OR REPLACE TABLE a (LIKE b);",
            "CREATE EXTERNAL TABLE a (LIKE b);",
        ):
            with self.subTest(text=text):
                self.assertEqual(sources(text), [])

    def test_backtick_dialect_applies_to_the_whole_file(self):
        items = list(read_ddl("CREATE TABLE `b` (id int);\nCREATE TABLE a (LIKE b);"))
        self.assertEqual([item.like_sources for item in items], [(), ()])

    def test_alter_has_no_sources(self):
        self.assertEqual(sources("ALTER TABLE a ADD (LIKE b INCLUDING ALL);"), [])


if __name__ == "__main__":
    unittest.main()
