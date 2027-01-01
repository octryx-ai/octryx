"""Static DDL that ends or replaces a name is reported; look-alikes and dynamic SQL are not."""

import unittest
from unittest.mock import patch

from octryx_code_intelligence.sql_invalidations import invalidations


def found(text):
    return list(invalidations(text))


def keys(text):
    return [(table, column) for _, table, column in invalidations(text)]


class TableTests(unittest.TestCase):
    def test_drop_table(self):
        for text, expected in (
            ("DROP TABLE item;", ["item"]),
            ("drop table if exists App.Item cascade;", ["item"]),
            ("DROP TABLE a, app.b, c RESTRICT", ["a", "b", "c"]),
            ('DROP TABLE "app"."My ""Item""";', ['"My "Item""']),
            ("DROP /* one */ TABLE -- two\n item;", ["item"]),
        ):
            with self.subTest(text=text):
                self.assertEqual(keys(text), [(table, None) for table in expected])

    def test_renamed_and_moved_tables(self):
        for target in ("item", "ONLY item", "IF EXISTS item", "IF EXISTS ONLY app.item", "item *"):
            for action, expected in (
                ("RENAME TO other", ["item", "other"]),
                ('RENAME TO "Other"', ["item", '"Other"']),
                # The unqualified key covers the table in the old and in the new schema.
                ("SET SCHEMA archive", ["item"]),
            ):
                with self.subTest(target=target, action=action):
                    self.assertEqual(keys(f"ALTER TABLE {target} {action};"), [(table, None) for table in expected])

    def test_an_unclear_new_name_does_not_hide_the_old_one(self):
        self.assertEqual(keys('ALTER TABLE item RENAME TO U&"other";'), [("item", None)])


class SchemaTests(unittest.TestCase):
    def test_a_dropped_or_renamed_schema_makes_every_table_uncertain(self):
        for statement in (
            "DROP SCHEMA app CASCADE;",
            "drop schema if exists app, other;",
            "DROP SCHEMA :name CASCADE;",
            "ALTER SCHEMA app RENAME TO old_app;",
            'ALTER SCHEMA "App" RENAME TO app;',
            "DO $$ BEGIN DROP SCHEMA app CASCADE; END $$;",
            "DO $$ BEGIN IF true THEN ALTER SCHEMA app RENAME TO old_app; END IF; END $$;",
            "DO $$ BEGIN EXECUTE 'DROP SCHEMA app CASCADE'; END $$;",
        ):
            with self.subTest(statement=statement):
                self.assertEqual(found(f"SELECT 1;\n{statement}"), [(2, "*", None)])

    def test_other_schema_statements(self):
        for text in (
            "CREATE SCHEMA app;",
            "ALTER SCHEMA app OWNER TO admin;",
            "ALTER SCHEMA rename OWNER TO admin;",
            "SET SCHEMA 'app';",
            "COMMENT ON SCHEMA app IS 'DROP SCHEMA app';",
        ):
            with self.subTest(text=text):
                self.assertEqual(found(text), [])


class ColumnTests(unittest.TestCase):
    def test_dropped_and_renamed_columns(self):
        for action, column in (
            ("DROP COLUMN a", "a"),
            ("DROP a", "a"),
            ("DROP COLUMN IF EXISTS A CASCADE", "a"),
            ("DROP IF EXISTS a RESTRICT", "a"),
            ('DROP COLUMN "Mixed Name"', '"Mixed Name"'),
            ('DROP "constraint"', "constraint"),
            ("RENAME COLUMN a TO b", "a"),
            ("RENAME a TO b", "a"),
            ('RENAME "constraint" TO b', "constraint"),
        ):
            with self.subTest(action=action):
                self.assertEqual(keys(f"ALTER TABLE app.item {action};"), [("item", column)])

    def test_every_action_of_a_statement_counts(self):
        text = "ALTER TABLE item DROP a, ADD COLUMN n numeric(10, 2), DROP CONSTRAINT c, DROP COLUMN b CASCADE;"
        self.assertEqual(keys(text), [("item", "a"), ("item", "b")])


class LineTests(unittest.TestCase):
    def test_the_line_is_the_start_of_the_statement(self):
        text = "SELECT 1;\n\nALTER TABLE item\n  DROP a,\n  DROP b;\nDROP TABLE\n  item;"
        self.assertEqual(found(text), [(3, "item", "a"), (3, "item", "b"), (6, "item", None)])

    def test_lines_in_a_do_block(self):
        text = "SELECT 1;\nDO $$\nBEGIN\n  IF true THEN\n    DROP TABLE item;\n  END IF;\nEND $$;\nDROP TABLE other;"
        self.assertEqual(found(text), [(5, "item", None), (8, "other", None)])

    def test_lines_in_execute(self):
        for quote in ("'", "$q$"):
            text = f"DO $$\nBEGIN\n  EXECUTE {quote}\n    DROP TABLE item{quote};\n  DROP TABLE other;\nEND $$;"
            with self.subTest(quote=quote):
                self.assertEqual(found(text), [(4, "item", None), (5, "other", None)])


class DoBlockTests(unittest.TestCase):
    def test_static_statements_count_in_every_branch(self):
        for body in (
            "BEGIN DROP TABLE item; END",
            "BEGIN NULL; DROP TABLE item; END",
            "DECLARE n int; BEGIN IF n > 0 THEN DROP TABLE item; END IF; END",
            "BEGIN IF true THEN NULL; ELSE DROP TABLE item; END IF; END",
            "BEGIN FOR i IN 1..2 LOOP DROP TABLE item; END LOOP; END",
            "BEGIN FOR r IN EXECUTE 'SELECT 1' LOOP DROP TABLE item; END LOOP; END",
            "BEGIN <<step>> DROP TABLE item; END",
            "BEGIN NULL; EXCEPTION WHEN others THEN DROP TABLE item; END",
        ):
            for text in (
                f"DO $$ {body} $$;",
                f"DO LANGUAGE plpgsql $x$ {body} $x$;",
                f"DO $$ {body} $$ LANGUAGE 'plpgsql'",
            ):
                with self.subTest(text=text):
                    self.assertEqual(keys(text), [("item", None)])

    def test_columns(self):
        text = "DO $$ BEGIN ALTER TABLE item DROP a, DROP b; ALTER TABLE item RENAME c TO d; END $$;"
        self.assertEqual(keys(text), [("item", "a"), ("item", "b"), ("item", "c")])

    def test_static_execute(self):
        for argument, expected in (
            ("'DROP TABLE item'", [("item", None)]),
            ("'DROP TABLE IF EXISTS app.item CASCADE;'", [("item", None)]),
            ("$q$DROP TABLE item$q$", [("item", None)]),
            ("'ALTER TABLE app.item RENAME TO old_item'", [("item", None), ("old_item", None)]),
            ("'ALTER TABLE app.item DROP COLUMN label'", [("item", "label")]),
            ("'ALTER TABLE item ALTER a SET DEFAULT ''x'', DROP b'", [("item", "b")]),
            ("'ALTER TABLE item DROP a; DROP TABLE other'", [("item", "a"), ("other", None)]),
        ):
            for body in (f"EXECUTE {argument};", f"IF true THEN EXECUTE {argument}; END IF;"):
                with self.subTest(body=body):
                    self.assertEqual(keys(f"DO $$ BEGIN {body} END $$;"), expected)

    def test_dynamic_execute(self):
        for argument in (
            "'DROP TABLE ' || name",
            "'DROP TABLE item' || suffix",
            "name || 'DROP TABLE item'",
            "format('ALTER TABLE %I DROP COLUMN a', name)",
            "'DROP TABLE item_%s'",
            "'DROP TABLE %I'",
            "E'DROP TABLE item'",
            "'DROP TABLE item -- \\'",
            "'SELECT ''DROP TABLE item'''",
        ):
            with self.subTest(argument=argument):
                self.assertEqual(found(f"DO $$ BEGIN EXECUTE {argument}; END $$;"), [])

    def test_other_literals_and_bodies(self):
        for text in (
            "EXECUTE 'DROP TABLE item';",
            "DO $$ BEGIN PERFORM run($q$; DROP TABLE item; $q$); END $$;",
            "DO $$ BEGIN RAISE NOTICE '; DROP TABLE item;'; END $$;",
            "DO $$ BEGIN /* a; /* b */ DROP TABLE item; */ NULL; END $$;",
            "DO 'BEGIN DROP TABLE item; END';",
            "DO $$ BEGIN DROP TABLE item; END $$ LANGUAGE plperl;",
            "DO $$ BEGIN DROP TABLE item; END",
            "CREATE FUNCTION f() RETURNS void LANGUAGE plpgsql AS $$ BEGIN DROP TABLE item; END $$;",
        ):
            with self.subTest(text=text):
                self.assertEqual(found(text), [])


class RejectionTests(unittest.TestCase):
    def test_other_statements(self):
        for text in (
            "ALTER TABLE item RENAME CONSTRAINT a TO b;",
            "ALTER TABLE item DROP CONSTRAINT a;",
            "ALTER TABLE item DROP CONSTRAINT IF EXISTS a CASCADE;",
            "ALTER TABLE item ALTER COLUMN a DROP DEFAULT, ALTER b DROP NOT NULL;",
            "ALTER TABLE item ADD COLUMN a int, SET TABLESPACE fast;",
            "ALTER TABLE item DROP PRIMARY KEY;",
            "ALTER INDEX item RENAME TO other;",
            "ALTER VIEW item RENAME COLUMN a TO b;",
            "DROP INDEX item;",
            "DROP VIEW item;",
            "INSERT INTO item VALUES (1) ON CONFLICT DO NOTHING;",
        ):
            with self.subTest(text=text):
                self.assertEqual(found(text), [])

    def test_incomplete_or_unclear_names(self):
        for text in (
            "DROP TABLE;",
            "DROP TABLE item,;",
            "DROP TABLE :name;",
            "DROP TABLE item_%s;",
            'DROP TABLE U&"item";',
            "ALTER TABLE item DROP COLUMN;",
            "ALTER TABLE item RENAME a;",
            'ALTER TABLE item DROP COLUMN U&"a";',
        ):
            with self.subTest(text=text):
                self.assertEqual(found(text), [])

    def test_comments_literals_and_data(self):
        for hidden in (
            "-- DROP TABLE item;\n",
            "/* ; DROP TABLE item; */",
            "/* a /* b */ ; DROP TABLE item; */",
            "SELECT '; DROP TABLE item;';",
            "SELECT 'it''s; DROP TABLE item;';",
            "SELECT E'\\'; DROP TABLE item;';",
            'SELECT 1 AS "; DROP TABLE item;";',
            "SELECT $$; DROP TABLE item;$$;",
            "SELECT $a$ $$; DROP TABLE item; $a$;",
            "COPY log FROM STDIN;\nx;\nDROP TABLE item;\n\\.\n",
            "\\copy log from stdin\nx;\nDROP TABLE item;\n\\.\n",
            "\\echo ; DROP TABLE item;\n",
        ):
            with self.subTest(hidden=hidden):
                self.assertEqual(keys(f"{hidden}\nDROP TABLE other;"), [("other", None)])


class LimitTests(unittest.TestCase):
    def test_a_long_statement_does_not_hide_the_next(self):
        with patch("octryx_code_intelligence.sql_invalidations.MAX_STATEMENT_TOKENS", 5):
            self.assertEqual(keys("INSERT INTO log VALUES (1, 2, 3, 4);\nDROP TABLE item;"), [("item", None)])


if __name__ == "__main__":
    unittest.main()
