"""Only a fully verified two-branch catalog check marks a CREATE TABLE statement as a fallback."""

import unittest
from unittest.mock import patch

from octryx_code_intelligence.sql_catalog_guard import catalog_fallbacks

DECLARATIONS = "ns TEXT := 'app'; tbl TEXT := 'item'; ready BOOLEAN; mode TEXT := 'full'; r RECORD;"
SCOPED = (
    "SELECT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema = ns AND table_name = tbl) INTO ready;"
)
UNSCOPED = "SELECT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_name = tbl) INTO ready;"
CREATE = "CREATE TABLE app.item(id int);"
CREATE_LINE = 10
FOUND = {CREATE_LINE: ("app", "item")}


def block(*, declarations=DECLARATIONS, test="ns IS NOT NULL AND ns != ''", scoped=SCOPED, unscoped=UNSCOPED,
          between="", condition="mode = 'full' AND NOT ready", create=CREATE, end="END IF;", tail=""):  # fmt: skip
    """Return a DO block whose guarded statement starts on CREATE_LINE."""
    lines = ("DO $$ DECLARE", declarations, "BEGIN", f"IF {test} THEN", scoped, "ELSE", unscoped, f"END IF; {between}",
             f"IF {condition} THEN", create, end, tail, "END; $$ LANGUAGE plpgsql;")  # fmt: skip
    return "\n".join(lines)


class CatalogCase(unittest.TestCase):
    def assert_found(self, *texts, expected=FOUND):
        for text in texts:
            with self.subTest(text=text):
                self.assertEqual(catalog_fallbacks(text, "app"), expected)

    def assert_open(self, *texts):
        self.assert_found(*texts, expected={})


class AcceptedTests(CatalogCase):
    def test_exact_structure(self):
        self.assert_found(block(), block(create="CREATE TABLE item(id int);"))

    def test_names_comments_case_and_whitespace(self):
        renamed = block()
        for old, new in (("ns", "v_space"), ("tbl", "v_rel"), ("ready", "v_seen"), ("mode", "v_kind")):
            renamed = renamed.replace(f"{old} ", f"{new} ").replace(f"{old})", f"{new})").replace(f"{old};", f"{new};")
        self.assert_found(
            renamed,
            block(condition="/* note */ MODE='full'   and not -- note\tREADY\n READY").replace("BEGIN\nIF", "BEGIN IF"),
            block().replace("SELECT EXISTS (", "select /* EXISTS */ exists("),
            block().replace("$$", "$body$"),
            block(create="create table APP.Item /* note */ (id int) WITH (fillfactor = 70);"),
            block(create='CREATE TABLE "app"."item" (id int);'),
        )

    def test_declaration_order_and_unused_record(self):
        self.assert_found(
            block(declarations="mode TEXT := 'full'; ready BOOLEAN; tbl TEXT := 'item'; ns TEXT := 'app';")
        )

    def test_mixed_case_name_keeps_its_comparison_form(self):
        text = block(declarations=DECLARATIONS.replace("'item'", "'Item'"), create='CREATE TABLE app."Item" (id int);')
        self.assert_found(text, expected={CREATE_LINE: ("app", '"Item"')})

    def test_later_statements_cannot_change_the_completed_guard(self):
        self.assert_found(
            block(tail="FOR r IN SELECT 1 LOOP EXECUTE format('ALTER TABLE %I.%I ADD x int', ns, tbl); END LOOP;"),
            block(tail="ready := false;"),
        )

    def test_several_blocks_and_other_statements(self):
        first = block()
        text = f"{first}\nCREATE TABLE app.other (id int);\n{first}"
        second = first.count("\n") + 2 + CREATE_LINE
        self.assert_found(text, expected={CREATE_LINE: ("app", "item"), second: ("app", "item")})

    def test_unqualified_name_follows_the_search_path(self):
        unqualified = block(create="CREATE TABLE item(id int);")
        self.assertEqual(catalog_fallbacks(unqualified, "other"), {})
        self.assertEqual(catalog_fallbacks(block(), "other"), FOUND)
        moved = {CREATE_LINE + 1: ("app", "item")}
        self.assertEqual(catalog_fallbacks(f"SET search_path TO app;\n{unqualified}", "other"), moved)
        self.assert_open(
            f"SET search_path TO other;\n{unqualified}",
            f"SELECT set_config('search_path', 'other', false);\n{unqualified}",
            f"CREATE TEMP TABLE item (id int);\n{unqualified}",
        )


class RejectedTests(CatalogCase):
    def test_declarations(self):
        for declarations in (
            DECLARATIONS.replace("'item'", "'other'"),
            DECLARATIONS.replace("'app'", "'other'"),
            DECLARATIONS.replace("'app'", "''"),
            DECLARATIONS.replace("'app'", "NULL"),
            DECLARATIONS.replace("'item'", "'ITEM'"),
            DECLARATIONS.replace("'item'", "E'item'"),
            DECLARATIONS.replace("'item'", "'it' || 'em'"),
            DECLARATIONS.replace("'item'", "lower('item')"),
            DECLARATIONS.replace("tbl TEXT := 'item'", "tbl TEXT"),
            DECLARATIONS.replace("tbl TEXT", "tbl VARCHAR(2)"),
            DECLARATIONS.replace("ready BOOLEAN", "ready TEXT := 'x'"),
            DECLARATIONS.replace("ready BOOLEAN;", ""),
            DECLARATIONS.replace("mode TEXT := 'full';", ""),
            DECLARATIONS + " tbl TEXT := 'other';",
            DECLARATIONS + " table_name TEXT := 'item';",
            DECLARATIONS + " x INTEGER := app.change();",
        ):
            self.assert_open(block(declarations=declarations))

    def test_branches(self):
        self.assert_open(
            block(test="ns IS NOT NULL"),
            block(test="ns IS NULL AND ns != ''"),
            block(test="ns IS NOT NULL OR ns != ''"),
            block(test="ns IS NOT NULL AND tbl != ''"),
            block(test="ns IS NOT NULL AND ns != 'app'"),
            block(scoped=UNSCOPED),
            block(unscoped=SCOPED),
            block(unscoped="ready := false;"),
            block(unscoped=""),
            block(scoped=SCOPED.replace("EXISTS", "NOT EXISTS")),
            block(scoped=SCOPED.replace("AND", "OR")),
            block(scoped=SCOPED.replace("= tbl", "= ns")),
            block(scoped=SCOPED.replace("= tbl", "= tbl AND false")),
            block(scoped=SCOPED.replace("= tbl", "= 'item'")),
            block(scoped=SCOPED.replace("information_schema.tables", "app.tables")),
            block(scoped=SCOPED.replace("information_schema.tables", "information_schema.columns")),
            block(unscoped=UNSCOPED.replace("ready", "mode")),
            block(scoped=f"EXECUTE '{SCOPED}';"),
            block(scoped=f"{SCOPED} ready := false;"),
        )

    def test_statements_between_check_and_guard(self):
        for statement in ("ready := false;", "tbl := 'other';", "EXECUTE 'SELECT false' INTO ready;", "NULL;"):
            self.assert_open(block(between=statement), block().replace("BEGIN\n", f"BEGIN {statement}\n"))

    def test_conditions(self):
        for condition in (
            "mode = 'full' AND ready",
            "mode = 'full' OR NOT ready",
            "mode != 'full' AND NOT ready",
            "mode = 'full' AND NOT ready OR true",
            "mode = 'full' AND NOT other",
            "mode = 'full' /* AND NOT ready */",
            "NOT (mode = 'full' AND NOT ready)",
        ):
            self.assert_open(block(condition=condition))

    def test_created_table(self):
        for create in (
            "CREATE TABLE app.other(id int);",
            "CREATE TABLE other.item(id int);",
            "CREATE TABLE db.app.item(id int);",
            'CREATE TABLE app."ITEM" (id int);',
            "CREATE TEMP TABLE item(id int);",
            "CREATE VIEW app.item AS SELECT 1;",
            f"EXECUTE '{CREATE}';",
            f"NULL; {CREATE}",
            f"{CREATE} {CREATE}",
        ):
            self.assert_open(block(create=create))
        self.assert_open(block(end=f"ELSE {CREATE} END IF;"))

    def test_line_shared_with_another_create_is_open(self):
        self.assert_open(block(end=f"END IF; {CREATE}").replace(f"{CREATE}\nEND IF", f"{CREATE} END IF"))

    def test_text_that_is_not_a_verified_block(self):
        text = block()
        self.assert_open(
            "",
            text.replace("plpgsql", "plperl"),
            text.replace("END; $$", "$$"),
            text.replace("END; $$ LANGUAGE plpgsql;", "END;"),
            f"/* {text} */",
            f"/* a /* b */ {text} */",
            f"SELECT $x$ {text} $x$;",
            f"CREATE FUNCTION f() RETURNS void AS {text[3:]}",
            f"COPY t FROM stdin;\n{text}\n\\.\n",
            block(between="/* a /* b */ c */"),
            f"CREATE TABLE `other` (id int);\n{text}",
        )

    def test_guard_beyond_the_token_limit_is_open(self):
        with patch("octryx_code_intelligence.sql_catalog_guard.MAX_GUARD_TOKENS", 60):
            self.assert_open(block())


if __name__ == "__main__":
    unittest.main()


class ConstraintTests(CatalogCase):
    def test_constraint_in_guarded_branch(self):
        statement = "ALTER TABLE item ADD CONSTRAINT fk FOREIGN KEY(id) REFERENCES parent(id);"
        self.assert_found(block(end=statement + " END IF;"))
        self.assert_open(block(end=statement + " ELSE " + CREATE + " END IF;"))
