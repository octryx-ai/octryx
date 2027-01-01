"""Literal DDL inside PostgreSQL DO blocks is read; dynamic and malformed SQL is not."""

import unittest
from unittest.mock import patch

from octryx_code_intelligence.entities import resource_entities
from octryx_code_intelligence.sql_ddl import Index, read_ddl

TABLE = "CREATE TABLE no (id int);"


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
    return f"DO $$ BEGIN {statements} END; $$;"


class ExtractionTests(unittest.TestCase):
    def test_statements_keep_the_lines_of_the_file(self):
        text = (
            "CREATE TABLE before (id int);\n"
            "DO\n$$\nBEGIN\n"
            "  CREATE TABLE app.item (\n    id int,\n    note text\n  );\n"
            "  ALTER TABLE app.item\n    ADD COLUMN size int;\n"
            "  CREATE INDEX by_size ON app.item (size);\n"
            "END;\n$$;\n"
            "CREATE TABLE after (id int);\n"
        )
        self.assertEqual(
            summary(text),
            [
                ("table", "before", 1, 1),
                ("table", "app.item", 5, 8),
                ("alter", "app.item", 9, 10),
                ("index", "by_size", 11, 11),
                ("table", "after", 14, 14),
            ],
        )
        table = list(read_ddl(text))[1]
        self.assertEqual([(column.name.text, column.start) for column in table.columns], [("id", 6), ("note", 7)])

    def test_accepted_headers(self):
        body = "BEGIN CREATE TABLE yes (id int); END"
        for text in (
            f"DO $$ {body}; $$;",
            f"do $$ {body} $$",
            f"DO $body$ {body}; $body$;",
            f"DO $$ {body}; $$ LANGUAGE plpgsql;",
            f"DO LANGUAGE 'plpgsql' $$ {body}; $$;",
            f"DO -- note\n/* note */ $$ {body}; $$ /* note */ ;",
            f"\\set ON_ERROR_STOP on\nDO $$ {body}; $$;",
            f"DO $$ <<outer>> DECLARE total int := 0; {body} outer; $$;",
        ):
            with self.subTest(text=text):
                self.assertEqual(found(text), ["yes"])

    def test_control_flow(self):
        text = block(
            "PERFORM 1 FROM pg_class WHERE relname = 'a';\n"
            "IF NOT FOUND THEN CREATE TABLE a (id int);\n"
            "ELSIF CASE WHEN true THEN true ELSE false END THEN CREATE TABLE b (id int);\n"
            "ELSE CREATE TABLE c (id int); END IF;\n"
            "FOR i IN 1..2 LOOP CREATE TABLE d (id int); END LOOP;\n"
            "CASE 1 WHEN 1 THEN CREATE TABLE e (id int); ELSE NULL; END CASE;\n"
            "BEGIN CREATE TABLE f (id int); EXCEPTION WHEN duplicate_table THEN ALTER TABLE f ADD x int; END;\n"
            "CREATE INDEX IF NOT EXISTS g ON f (x);"
        )
        self.assertEqual(found(text), ["a", "b", "c", "d", "e", "f", "f", "g"])

    def test_adjacent_blocks_are_separate(self):
        first, second = (block(f"CREATE TABLE {name} (id int);") for name in ("a", "b"))
        self.assertEqual(found(f"{first}\nDO $$ {TABLE} $$;\n{second}"), ["a", "b"])

    def test_array_defaults_do_not_add_columns(self):
        text = block("CREATE TABLE a (tags text[] DEFAULT ARRAY['x]', 'y'], grid int[] DEFAULT ARRAY[[1,2],[3,4]]);")
        (table,) = read_ddl(text)
        self.assertEqual([column.name.text for column in table.columns], ["tags", "grid"])

    def test_declarations_reach_the_entity_graph(self):
        graph = resource_entities({"a.sql": block("CREATE TABLE a (id int);\nCREATE INDEX i ON a (id);")})
        self.assertEqual(graph["warnings"], [])
        self.assertEqual({node["qualified_name"] for node in graph["nodes"]}, {"a", "a.id", "a.i"})


class SkippedTextTests(unittest.TestCase):
    def test_static_execute_preserves_the_following_declaration(self):
        self.assertEqual(found(block(f"EXECUTE '{TABLE}'; CREATE TABLE yes (id int);")), ["no", "yes"])

    def test_quoted_and_dynamic_sql(self):
        for statement in (
            f"EXECUTE 'it''s; {TABLE}';",
            f"EXECUTE E'it\\'s; {TABLE}';",
            f"EXECUTE $q$ {TABLE} $q$;",
            f"EXECUTE $Q$ $q$; {TABLE} $Q$;",
            f"EXECUTE format('%s', $q$ {TABLE} $q$);",
            f"EXECUTE (ARRAY['a]; {TABLE}'])[1];",
            f"-- {TABLE}\n",
            f"/* {TABLE} */",
            f"CREATE FUNCTION f() RETURNS void LANGUAGE plpgsql AS $f$ BEGIN {TABLE} END $f$;",
            "GRANT CREATE ON SCHEMA app TO someone;",
            "CREATE VIEW no AS SELECT 1;",
        ):
            with self.subTest(statement=statement):
                self.assertEqual(found(block(f"{statement} CREATE TABLE yes (id int);")), ["yes"])

    def test_other_quoted_bodies(self):
        body = f"BEGIN {TABLE} END;"
        for text in (
            f"DO $$ {body} $$ LANGUAGE plperl;",
            f"DO LANGUAGE plpython3u $$ {body} $$;",
            f"DO '{body}';",
            f"DO $$ {TABLE} $$;",
            f"SELECT $$ {body} $$;",
            f"SELECT 'DO $$ {body} $$;';",
            f"-- DO $$ {body} $$;\n",
            f"CREATE FUNCTION f() RETURNS void AS $$ {body} $$ LANGUAGE plpgsql;",
            f"CREATE PROCEDURE p() LANGUAGE plpgsql AS $$ {body} $$;",
        ):
            with self.subTest(text=text):
                self.assertEqual(found(f"{text}\nCREATE TABLE yes (id int);"), ["yes"])

    def test_malformed_blocks_are_skipped_as_a_whole(self):
        for body in (
            f"BEGIN {TABLE}",
            f"BEGIN IF true THEN {TABLE} END IF;",
            f"BEGIN IF true THEN {TABLE} END LOOP; END;",
            f"BEGIN {TABLE} END; {TABLE} END;",
            f"{TABLE} BEGIN END;",
            "BEGIN CREATE TABLE no (id int) END;",
            f"BEGIN /* a /* b */ {TABLE} */ END;",
        ):
            with self.subTest(body=body):
                self.assertEqual(found(f"DO $$ {body} $$;\nCREATE TABLE yes (id int);"), ["yes"])

    def test_unterminated_body(self):
        self.assertEqual(found(f"DO $$ BEGIN {TABLE} END;"), [])


class LimitTests(unittest.TestCase):
    def test_statement_limit_is_reported_and_later_statements_are_read(self):
        cuts = []
        text = block("CREATE TABLE a (id int, x int, y int); CREATE INDEX i ON a (id);")
        with patch("octryx_code_intelligence.sql_tokens.MAX_STATEMENT_TOKENS", 9):
            items = list(read_ddl(text, on_limit=lambda: cuts.append(True)))
        self.assertEqual(cuts, [True])
        self.assertEqual([item.name[0].text for item in items], ["a", "i"])


if __name__ == "__main__":
    unittest.main()
