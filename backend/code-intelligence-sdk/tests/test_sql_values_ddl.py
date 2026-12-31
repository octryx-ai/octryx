"""Columns that a DO block adds from literal VALUES rows are read; anything dynamic is not."""

import re
import unittest
from unittest.mock import patch

from octryx_code_intelligence.sql_values_ddl import values_alters

DECLARATIONS = "ns text := 'app';\n  tbl CONSTANT text := 'item';\n  rec record;"
ROWS = "('a', 'int', '', null),\n    ('b', 'varchar(10)', ' NOT NULL', null)"
GUARD = "table_schema = ns AND table_name = tbl AND column_name = rec.col"
FORMAT = "'ALTER TABLE %I.%I ADD COLUMN %I %s %s', ns, tbl, rec.col, rec.typ, rec.opts"


def loop(rows=ROWS, guard=GUARD, arguments=FORMAT):
    return (
        f"FOR rec IN SELECT * FROM (VALUES\n    {rows}\n  ) AS defs(col, typ, opts, doc) LOOP\n"
        f"    IF NOT EXISTS (SELECT 1 FROM information_schema.columns WHERE {guard}) THEN\n"
        f"      EXECUTE format({arguments});\n    END IF;\n  END LOOP;"
    )


LOOP = loop()


def block(body=LOOP, declarations=DECLARATIONS):
    return f"DO $$\nDECLARE\n  {declarations}\nBEGIN\n  {body}\nEND;\n$$;\n"


def found(text):
    """Return the table name and the column names of every recognized loop."""
    return [
        (".".join(part.text for part in item.name), [column.name.text for column in item.columns])
        for item in values_alters(text)
    ]


EXPECTED = [("app.item", ["a", "b"])]


class RecognitionTests(unittest.TestCase):
    def test_columns_keep_the_lines_of_their_rows(self):
        text = "SELECT 1;\n" + block()
        (relation,) = values_alters(text)
        lines = text.splitlines()
        first = next(number for number, line in enumerate(lines, 1) if "FOR rec" in line)
        last = next(number for number, line in enumerate(lines, 1) if "END LOOP" in line)
        self.assertEqual((relation.kind, relation.start, relation.end), ("alter", first, last))
        self.assertEqual(
            [(column.name.text, column.start, column.end) for column in relation.columns],
            [("a", first + 1, first + 1), ("b", first + 2, first + 2)],
        )
        self.assertEqual((relation.foreign_keys, relation.indexes), ([], []))

    def test_a_row_may_span_lines(self):
        (relation,) = values_alters(block(loop("('a',\n 'int',\n '', 'first; row')")))
        (column,) = relation.columns
        self.assertEqual(column.end - column.start, 2)

    def test_names_are_arbitrary(self):
        text = block()
        for old, new in (("ns", "target_ns"), ("tbl", '"My Table"'), ("rec", "r"), ("defs", "v"), ("opts", "extra")):
            text = re.sub(rf"\b{old}\b", new, text)
        self.assertEqual(found(text), EXPECTED)

    def test_accepted_declarations(self):
        for value in ("ns text = 'app';", "ns varchar DEFAULT 'app';", "NS CONSTANT name NOT NULL := 'app';"):
            with self.subTest(value=value):
                self.assertEqual(found(block(declarations=f"{value} tbl text := 'item'; rec record;")), EXPECTED)

    def test_values_are_exact_identifiers(self):
        text = block(loop("('Mixed Name', 'int', '', null)")).replace("'item'", "'Item'")
        (relation,) = values_alters(text)
        self.assertEqual([part.key for part in relation.name], ["app", '"Item"'])
        self.assertEqual(relation.columns[0].name.key, '"Mixed Name"')

    def test_other_statements_are_allowed(self):
        for before in (
            "RAISE NOTICE 'ns := %', ns;",
            "CREATE TABLE IF NOT EXISTS app.item (id int);",
            "EXECUTE format('CREATE SCHEMA IF NOT EXISTS %I', ns);",
            "INSERT INTO log VALUES (ns, tbl);",
            "SELECT count(*) INTO total FROM pg_class;",
            "PERFORM ns::regnamespace;",
            "-- ns := 'other';\n",
            "FOR i IN 1..2 LOOP total := i; END LOOP;",
            "<<columns_loop>>",
        ):
            with self.subTest(before=before):
                self.assertEqual(found(block(f"{before}\n{LOOP}\nRAISE NOTICE 'done';")), EXPECTED)

    def test_a_nested_loop_is_read(self):
        self.assertEqual(found(block(f"IF true THEN {LOOP} END IF;")), EXPECTED)

    def test_several_loops_and_blocks(self):
        second = loop("('c', 'text', null, null)")
        self.assertEqual(found(block(f"{LOOP}\n{second}") + block()), [*EXPECTED, ("app.item", ["c"]), *EXPECTED])

    def test_safe_types_and_options(self):
        for kind in (
            "bigint", "numeric(10, 2)", "text[]", "double precision", "app.status", "character varying(20)",
            "timestamp(3) with time zone", "TIMESTAMP WITHOUT TIME ZONE",
        ):  # fmt: skip
            with self.subTest(kind=kind):
                self.assertEqual(found(block(loop(f"('a', '{kind}', '', null)"))), [("app.item", ["a"])])
        for options in (
            "NULL", "' NOT NULL DEFAULT 0'", "'DEFAULT ''it''''s; x'' NOT NULL'", "'default now()'",
            "'DEFAULT ''{}''::jsonb'", "'DEFAULT false'", "'UNIQUE'",
        ):  # fmt: skip
            with self.subTest(options=options):
                self.assertEqual(found(block(loop(f"('a', 'int', {options}, null)"))), [("app.item", ["a"])])

    def test_a_repeated_column_is_added_once(self):
        self.assertEqual(found(block(loop(f"{ROWS}, ('a', 'text', '', null)"))), EXPECTED)


class RejectionTests(unittest.TestCase):
    def assert_rejected(self, text):
        self.assertEqual(found(text), [])

    def test_only_plpgsql_do_blocks_are_read(self):
        text = block()
        for other in (
            LOOP,
            text.replace("$$;", "$$ LANGUAGE plperl;"),
            text.replace("DO $$", "CREATE FUNCTION f() RETURNS void LANGUAGE plpgsql AS $$"),
            text.replace("END;\n$$", "$$"),
            text.replace("$$", "$q$").join(("SELECT $$ ", " $$;")),
            f"/* {text} */",
        ):
            with self.subTest(text=other):
                self.assert_rejected(other)

    def test_writes_to_a_name(self):
        for statement in (
            "ns := 'other';",
            "tbl = 'other';",
            '"ns" := \'other\';',
            "SELECT 'x' INTO ns;",
            "SELECT 'x', 'y' INTO STRICT total, tbl;",
            "INSERT INTO log VALUES (1) RETURNING name INTO ns;",
            "EXECUTE 'SELECT 1' INTO tbl;",
            "FETCH cur INTO ns;",
            "GET DIAGNOSTICS tbl = ROW_COUNT;",
            "FOR ns IN SELECT 'x' LOOP NULL; END LOOP;",
            "FOR total, tbl IN SELECT 'x', 'y' LOOP NULL; END LOOP;",
            "FOREACH ns IN ARRAY names LOOP NULL; END LOOP;",
            "CALL rename(ns);",
            "IF true THEN ns := 'other'; END IF;",
        ):
            for body in (f"{statement}\n{LOOP}", f"{LOOP}\n{statement}"):
                with self.subTest(body=body):
                    self.assert_rejected(block(body))

    def test_shadowed_and_aliased_names(self):
        self.assert_rejected(block(f"DECLARE ns text := 'other'; BEGIN {LOOP} END;"))
        self.assert_rejected(block(declarations=f"{DECLARATIONS} other ALIAS FOR ns;"))
        # A variable named like a catalog column is ambiguous in the condition.
        self.assert_rejected(re.sub(r"\btbl\b", "table_name", block()))

    def test_declarations_without_a_simple_constant(self):
        for value in (
            "ns text;",
            "ns text := current_schema();",
            "ns text := 'a' || 'pp';",
            "ns text := other;",
            "ns text := E'app';",
            "ns text := 'a\\pp';",
            "ns text := '';",
            f"ns text := '{'x' * 64}';",
            "ns varchar(2) := 'app';",
            "ns int := '1';",
            "ns text := 'app'; ns text := 'other';",
            "",
        ):
            with self.subTest(value=value):
                self.assert_rejected(block(declarations=f"{value} tbl text := 'item'; rec record;"))

    def test_dynamic_or_malformed_rows(self):
        for row in (
            "(prefix, 'int', '', null)",
            "('a' || 'b', 'int', '', null)",
            "(lower('A'), 'int', '', null)",
            "(E'a', 'int', '', null)",
            "('a\\b', 'int', '', null)",
            "(null, 'int', '', null)",
            "('', 'int', '', null)",
            "('a', null, '', null)",
            "('a', 'int', '')",
            "('a', 'int', '', null, null)",
            "('a', 'int', '', (SELECT 1))",
            f"('{'é' * 32}', 'int', '', null)",
        ):
            with self.subTest(row=row):
                self.assert_rejected(block(loop(f"('ok', 'int', '', null), {row}")))

    def test_unsafe_fragments(self):
        for kind in ("", "int, ADD x int", "int; DROP TABLE t", "int -- x", "int REFERENCES t", "int NOT NULL", "a(b)"):
            with self.subTest(kind=kind):
                self.assert_rejected(block(loop(f"('a', '{kind}', '', null)")))
        for options in (
            ", ADD COLUMN x int", "; DROP TABLE t", "-- x", "/* x */", "REFERENCES t (id)", "CHECK (a > 0)",
            "DEFAULT run()", "DEFAULT (SELECT 1)", "DEFAULT ''x", "NOT NULLDEFAULT 1", "%s",
        ):  # fmt: skip
            with self.subTest(options=options):
                self.assert_rejected(block(loop(f"('a', 'int', '{options}', null)")))

    def test_other_guards(self):
        for guard in (
            "table_name = tbl AND column_name = rec.col",
            "table_schema = tbl AND table_name = ns AND column_name = rec.col",
            "table_schema = 'app' AND table_name = tbl AND column_name = rec.col",
            "table_schema = ns AND table_name = tbl AND column_name = rec.typ",
            "table_schema = ns AND table_name = tbl AND column_name = other.col",
            f"{GUARD} OR true",
        ):
            with self.subTest(guard=guard):
                self.assert_rejected(block(loop(guard=guard)))

    def test_other_execute_arguments(self):
        for old, new in (
            ("ADD COLUMN", "DROP COLUMN"),
            ("ALTER TABLE", "ALTER VIEW"),
            ("%I.%I", "%s.%I"),
            ("%s %s'", "%s %s; DROP TABLE t'"),
            ("%s %s'", "%s %s' || extra"),
            ("%s %s'", "%2$s %1$s'"),
            ("'ALTER", "E'ALTER"),
            ("ns, tbl", "tbl, ns"),
            ("ns, tbl", "ns, lower(tbl)"),
            ("rec.col", "rec.doc"),
            ("rec.typ, rec.opts", "rec.opts, rec.typ"),
            ("rec.opts", "rec.missing"),
            ("rec.opts", "rec.opts, ns"),
            ("rec.opts", "other.opts"),
        ):
            with self.subTest(old=old, new=new):
                self.assertIn(old, FORMAT)
                self.assert_rejected(block(loop(arguments=FORMAT.replace(old, new))))

    def test_other_loop_shapes(self):
        for old, new in (
            ("NOT EXISTS", "EXISTS"),
            ("SELECT *", "SELECT DISTINCT *"),
            (") AS defs(", ") AS defs(extra, "),
            ("col, typ, opts, doc", "col, typ, opts, col"),
            ("doc) LOOP", "doc) WHERE col <> 'a' LOOP"),
            ("information_schema.columns", "app.columns"),
            ("END IF;", "ELSE NULL; END IF;"),
            ("END IF;", "END IF; EXIT;"),
            ("    IF NOT", "    CONTINUE; IF NOT"),
            ("rec.opts);", "rec.opts) USING ns;"),
        ):
            with self.subTest(old=old, new=new):
                self.assertIn(old, LOOP)
                self.assert_rejected(block(LOOP.replace(old, new)))

    def test_a_rejected_loop_does_not_hide_another(self):
        self.assertEqual(found(block(f"{loop('(x, y, z, null)')}\n{LOOP}")), EXPECTED)


class LimitTests(unittest.TestCase):
    def test_large_blocks_and_row_lists_are_skipped(self):
        for limit in ("MAX_STATEMENT_TOKENS", "MAX_ADDED_COLUMNS"):
            with self.subTest(limit=limit), patch(f"octryx_code_intelligence.sql_values_ddl.{limit}", 1):
                self.assertEqual(found(block()), [])


if __name__ == "__main__":
    unittest.main()


class GeneratedTests(unittest.TestCase):
    def test_only_simple_stored_expressions(self):
        for expr in ('"value"', 'other', 'left(other, 128)', 'RIGHT(other,3)', 'fn(other)', 'other); DROP TABLE t; --'):
            kind = f'varchar(128) GENERATED ALWAYS AS ({expr}) STORED'
            result = found(block(loop(f"('part', '{kind}', '', null)")))
            self.assertEqual(result, [] if expr.startswith(('fn', 'other)')) else [('app.item', ['part'])], expr)

    def test_stored_concatenation_and_encoding(self):
        for expr in ("a || '-' || b", "a || '_' || cast(b as text)", "encode((x)::bytea, 'hex'::text)"):
            kind = f"text generated always as ({expr}) stored".replace("'", "''")
            self.assertEqual(found(block(loop(f"('part', '{kind}', '', null)"))), [('app.item', ['part'])])

    def test_cut_blocks_are_reported(self):
        from octryx_code_intelligence import SqlDatabase, SqlPlan
        from octryx_code_intelligence.entities import entity_report

        plan = SqlPlan((SqlDatabase(("a.sql",), (), default_schema="app"),))
        for limit in ("sql_values_ddl.MAX_STATEMENT_TOKENS", "sql_values_ddl.MAX_ADDED_COLUMNS",
                      "sql_guards.MAX_BLOCK_TOKENS", "sql_catalog_guard.MAX_GUARD_TOKENS"):
            with self.subTest(limit=limit), patch("octryx_code_intelligence." + limit, 1):
                self.assertTrue(entity_report({"a.sql": block()}, sql_plan=plan)[1].incomplete)
