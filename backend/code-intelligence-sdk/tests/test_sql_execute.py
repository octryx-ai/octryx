"""EXECUTE of one static literal in a DO block declares its table or index; all other dynamic SQL is ignored."""

import unittest
from unittest.mock import patch

from octryx_code_intelligence.entities import entity_report
from octryx_code_intelligence.sql_ddl import Index, read_ddl

TABLE = "CREATE TABLE no (id int)"
AFTER = "CREATE TABLE yes (id int);"


def summary(text):
    """Return kind, written name, first and last line of every declaration."""
    return [
        (
            "index" if isinstance(item, Index) else item.kind,
            ".".join(part.text for part in item.name),
            item.start,
            item.end,
        )
        for item in read_ddl(text)
    ]


def found(text):
    return [name for _, name, _, _ in summary(text)]


def block(statements):
    return f"DO $do$ BEGIN {statements} END; $do$;"


class StaticLiteralTests(unittest.TestCase):
    def test_accepted_statements(self):
        for sql, expected in (
            ("CREATE TABLE a (id int)", ("table", "a")),
            ("CREATE TABLE a (id int CHECK (id % 2 = 0))", ("table", "a")),
            ("CREATE TABLE a (id int);", ("table", "a")),
            ("CREATE TABLE a (id int); -- done", ("table", "a")),
            ("/* note; */ CREATE TABLE IF NOT EXISTS app.a (id int)", ("table", "app.a")),
            ("CREATE TABLE a AS SELECT 1 AS id", ("table", "a")),
            ("CREATE TABLE a AS WITH x AS (SELECT 1) SELECT * FROM x", ("table", "a")),
            ("CREATE TABLE a (note text DEFAULT $$x; y$$)", ("table", "a")),
            ("CREATE UNIQUE INDEX i ON a USING btree (id) WHERE id > 0", ("index", "i")),
            ("alter table only a add column x int", ("alter", "a")),
        ):
            with self.subTest(sql=sql):
                self.assertEqual(summary(block(f"EXECUTE '{sql}';")), [(*expected, 1, 1)])

    def test_multiline_literals_keep_the_lines_of_the_file(self):
        text = (
            "CREATE TABLE before (id int);\n"
            "DO $$\nBEGIN\n"
            "  EXECUTE '\n"
            "    CREATE TABLE app.item (\n"
            "      id int,\n"
            "      state text DEFAULT ''new\n''\n,"
            "      note text\n"
            "    )\n"
            "  ';\n"
            "  CREATE INDEX by_id ON app.item (id);\n"
            "  EXECUTE\n"
            "    'ALTER TABLE app.item\n"
            "       ADD COLUMN size int';\n"
            "END $$;\n"
            "CREATE TABLE after (id int);\n"
        )
        self.assertEqual(
            summary(text),
            [
                ("table", "before", 1, 1),
                ("table", "app.item", 5, 10),
                ("index", "by_id", 12, 12),
                ("alter", "app.item", 14, 15),
                ("table", "after", 17, 17),
            ],
        )
        table = list(read_ddl(text))[1]
        self.assertEqual(
            [(column.name.text, column.start, column.end) for column in table.columns],
            [("id", 6, 6), ("state", 7, 8), ("note", 9, 9)],
        )

    def test_doubled_quotes_are_one_quote(self):
        text = block("EXECUTE 'CREATE TABLE \"it''s\" (a text DEFAULT ''x, (; y'', b text DEFAULT '''', c int)';")
        (table,) = read_ddl(text)
        self.assertEqual(table.name[0].text, "it's")
        self.assertEqual([column.name.text for column in table.columns], ["a", "b", "c"])

    def test_conditional_statements(self):
        text = block(
            "IF NOT EXISTS (SELECT 1 FROM pg_class WHERE relname = 'a') THEN EXECUTE 'CREATE TABLE a (id int)';\n"
            "ELSE EXECUTE 'CREATE TABLE b (id int)'; END IF;\n"
            "FOR i IN 1..2 LOOP EXECUTE 'CREATE TABLE c (id int)'; END LOOP;\n"
            "BEGIN EXECUTE 'CREATE INDEX d ON a (id)';\n"
            "EXCEPTION WHEN others THEN EXECUTE /* note */ 'ALTER TABLE a ADD x int'; END;"
        )
        self.assertEqual(found(text), ["a", "b", "c", "d", "a"])

    def test_foreign_keys_and_columns_reach_the_entity_graph(self):
        text = block(
            "EXECUTE 'CREATE TABLE a (id int)';\n"
            "EXECUTE 'CREATE TABLE b (a_id int REFERENCES a (id))';\n"
            "EXECUTE 'CREATE INDEX i ON b (a_id)';"
        )
        graph, diagnostics = entity_report({"a.sql": text})
        self.assertEqual((graph["warnings"], diagnostics.unresolved, diagnostics.incomplete), ([], 0, False))
        self.assertEqual({node["qualified_name"] for node in graph["nodes"]}, {"a", "a.id", "b", "b.a_id", "b.i"})


class IgnoredStatementTests(unittest.TestCase):
    def assert_ignored(self, statement):
        with self.subTest(statement=statement):
            self.assertEqual(found(block(f"{statement} {AFTER}")), ["yes"])

    def test_other_expressions(self):
        for statement in (
            "EXECUTE query;",
            f"EXECUTE '{TABLE}' || suffix;",
            f"EXECUTE prefix || '{TABLE}';",
            f"EXECUTE '{TABLE}'\n' WITH (fillfactor = 70)';",
            f"EXECUTE '{TABLE}' USING 1;",
            f"EXECUTE '{TABLE}' INTO result;",
            f"EXECUTE '{TABLE}'::text;",
            f"EXECUTE ('{TABLE}');",
            f"EXECUTE format('{TABLE}');",
            f"EXECUTE CASE WHEN true THEN '{TABLE}' END;",
            f"FOR r IN EXECUTE '{TABLE}' LOOP NULL; END LOOP;",
            f"RETURN QUERY EXECUTE '{TABLE}';",
            f"PERFORM '{TABLE}';",
            f"query := '{TABLE}';",
            f"-- EXECUTE '{TABLE}';\n",
        ):
            self.assert_ignored(statement)

    def test_other_literals(self):
        for literal in (
            f"E'{TABLE}'",
            f"U&'{TABLE}'",
            f"N'{TABLE}'",
            f"$q${TABLE}$q$",
            "'CREATE TABLE no (id text DEFAULT ''a\\'')'",
            "'CREATE TABLE U&\"no\" (id int)'",
        ):
            self.assert_ignored(f"EXECUTE {literal};")

    def test_other_content(self):
        for sql in (
            "",
            "-- CREATE TABLE no (id int)",
            f"{TABLE}; {TABLE}",
            f"{TABLE}; DROP TABLE no",
            f"{TABLE} DROP TABLE no",
            f"{TABLE} ALTER TABLE no ADD x int",
            "CREATE TABLE app_%s (id int)",
            f"SELECT 1; {TABLE}",
            f"{TABLE} {TABLE}",
            f"{TABLE} SELECT 1",
            f"ALTER TABLE no ADD x int GENERATED ALWAYS AS IDENTITY {TABLE}",
            "DROP TABLE no",
            "TRUNCATE TABLE no",
            "CREATE VIEW no AS SELECT 1",
            "CREATE MATERIALIZED VIEW no AS SELECT 1",
            f"CREATE FUNCTION f() RETURNS void LANGUAGE sql AS $f$ {TABLE} $f$",
            f"DO $x$ BEGIN {TABLE}; END $x$",
            f"EXECUTE ''{TABLE}''",
            "CREATE TABLE %I (id int)",
            "CREATE TABLE no (id int DEFAULT $1)",
        ):
            self.assert_ignored(f"EXECUTE '{sql}';")

    def test_incomplete_content(self):
        for sql in (
            "CREATE TABLE no (id int",
            "CREATE TABLE no (id int))",
            "CREATE TABLE no (id int; x int)",
            "CREATE TABLE no (id text DEFAULT ''x)",
            'CREATE TABLE no ("id int)',
            "CREATE TABLE no (id text DEFAULT $x$a)",
            "CREATE TABLE no (id int) /* open",
            "CREATE TABLE no (id int) /*/",
            "CREATE TABLE no (id int) /* a /* b */ c */",
        ):
            self.assert_ignored(f"EXECUTE '{sql}';")

    def test_declarations_are_not_statements(self):
        text = f"DO $$ DECLARE execute text := '{TABLE}'; BEGIN {AFTER} END $$;"
        self.assertEqual(found(text), ["yes"])

    def test_text_outside_readable_blocks(self):
        execute = f"EXECUTE '{TABLE}';"
        for text in (
            execute,
            f"DO $$ BEGIN {execute} $$;",
            f"DO $$ BEGIN {execute} END $$ LANGUAGE plperl;",
            f"CREATE FUNCTION f() RETURNS void LANGUAGE plpgsql AS $$ BEGIN {execute} END $$;",
        ):
            with self.subTest(text=text):
                self.assertEqual(found(f"{text}\n{AFTER}"), ["yes"])


class LimitTests(unittest.TestCase):
    def test_statement_limit_is_reported_once_and_later_statements_are_read(self):
        cuts = []
        text = block("EXECUTE 'CREATE TABLE a (id int, x int, y int)'; EXECUTE 'CREATE INDEX i ON a (id)';")
        with patch("octryx_code_intelligence.sql_tokens.MAX_STATEMENT_TOKENS", 9):
            names = [item.name[0].text for item in read_ddl(text, on_limit=lambda: cuts.append(True))]
        self.assertEqual((names, cuts), (["a", "i"], [True]))


if __name__ == "__main__":
    unittest.main()
