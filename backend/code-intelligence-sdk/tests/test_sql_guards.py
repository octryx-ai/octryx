"""Only CREATE TABLE statements that provably skip an existing table count as guarded."""

import unittest
from unittest.mock import patch

from octryx_code_intelligence.sql_ddl import read_ddl
from octryx_code_intelligence.sql_guards import guarded_creates

SAFE = "CREATE TABLE IF NOT EXISTS app.item (id int);"
PLAIN = "CREATE TABLE app.item (id int);"
QUERY = "SELECT 1 FROM information_schema.tables WHERE table_name = v_name"
CHECK = f"SELECT EXISTS ({QUERY}) INTO v_exists;"
CREATE_LINE = 9


def block(*, name="v_name text := 'item';", flag="v_exists boolean;", check=CHECK, between="",
          condition="mode = 'full' AND NOT v_exists", create=PLAIN, after="END IF;"):  # fmt: skip
    """Return a guarded DO block whose CREATE statement starts on CREATE_LINE."""
    lines = ("DO $$", "DECLARE", name, flag, "BEGIN", check, between, f"IF {condition} THEN", create, after, "END; $$;")
    return "\n".join(lines)


class GuardCase(unittest.TestCase):
    def assert_guarded(self, *texts):
        for text in texts:
            with self.subTest(text=text):
                self.assertEqual(guarded_creates(text), {CREATE_LINE})

    def assert_open(self, *texts):
        for text in texts:
            with self.subTest(text=text):
                self.assertEqual(guarded_creates(text), set())


class ExplicitTests(GuardCase):
    def test_lines_of_explicit_guards(self):
        text = f"{PLAIN}\n\n{SAFE}\ncreate table -- note\n if /* note */ not exists app.b (id int);\n"
        self.assertEqual(guarded_creates(text), {3, 4})

    def test_explicit_guard_inside_blocks(self):
        self.assertEqual(guarded_creates(f"DO $$ BEGIN\n{SAFE}\nEND; $$;"), {2})
        self.assertEqual(guarded_creates(f"DO $$ BEGIN\nEXECUTE '\n{SAFE}';\nEND; $$;"), {3})
        # Control flow that hides a variable guard does not matter for an explicit one.
        self.assertEqual(guarded_creates(f"DO $$ BEGIN CASE WHEN true THEN\n{SAFE}\nEND CASE; END; $$;"), {2})

    def test_comments_and_strings_are_not_statements(self):
        self.assert_open(
            f"-- {SAFE}",
            f"/* {SAFE} */",
            f"/* a /* b */ {SAFE} */",
            f"SELECT '{SAFE}';",
            f"SELECT $x$ {SAFE} $x$;",
            f"COPY t FROM stdin;\n{SAFE}\n\\.\n",
            "CREATE TABLE app.item /* IF NOT EXISTS */ (id int);",
            "CREATE TABLE app.item (note text DEFAULT 'IF NOT EXISTS');",
            "CREATE INDEX IF NOT EXISTS i ON app.item (id);",
            "CREATE TEMP TABLE IF NOT EXISTS item (id int);",
        )

    def test_line_shared_with_an_open_create_is_not_guarded(self):
        for other in (PLAIN, "CREATE UNLOGGED TABLE app.b (id int);", f"DO $$ BEGIN {PLAIN} END; $$;",
                      f"DO $$ BEGIN EXECUTE '{PLAIN}'; END; $$;"):  # fmt: skip
            self.assert_open(f"{SAFE} {other}", f"{other} {SAFE}")
        self.assertEqual(guarded_creates(f"{SAFE} CREATE INDEX i ON app.item (id);"), {1})


class BlockGuardTests(GuardCase):
    def test_direct_guard(self):
        text = block()
        self.assert_guarded(text)
        self.assertEqual([item.start for item in read_ddl(text)], [CREATE_LINE])

    def test_equivalent_forms(self):
        inline = QUERY.replace("v_name", "'item'")
        self.assert_guarded(
            block().replace("v_name", "a").replace("v_exists", "B"),
            block(name="v_name CONSTANT varchar DEFAULT 'item';", flag="v_exists bool := false;"),
            block(condition="NOT v_exists"),
            block(condition="(mode = 'full' AND (NOT v_exists))"),
            block(condition="(mode = 'full' OR mode = 'part') AND NOT v_exists"),
            block(condition=f"NOT EXISTS ({QUERY})", check=""),
            block(check=f"SELECT EXISTS ({inline}) INTO v_exists;"),
            block(check=CHECK.replace("= v_name", "= v_name AND table_schema = 'app' AND table_type = 'BASE TABLE'")),
            block(create='CREATE TABLE "app"."item" (id int);'),
            block(create="CREATE TABLE APP.Item (id int);"),
            block(name="v_name text := 'Item';", create='CREATE TABLE app."Item" (id int);'),
            block(between="RAISE NOTICE 'state % %', v_name, v_exists;"),
            block(after="ELSE RAISE NOTICE 'skip %', v_name; END IF;"),
        )

    def test_guard_covers_nested_statements(self):
        nested = f"IF other THEN NULL; ELSE BEGIN\n{PLAIN}\nEND; END IF;"
        self.assertEqual(guarded_creates(block(create=nested)), {CREATE_LINE + 1})

    def test_other_branches_and_later_statements_are_open(self):
        self.assert_open(
            block(create="NULL;", after=f"ELSE\n{PLAIN} END IF;"),
            block(create="NULL;", after=f"ELSIF other THEN\n{PLAIN} END IF;"),
            block(create="NULL;", after=f"END IF;\n{PLAIN}"),
            block(create="NULL;", after=f"END IF;\nEXCEPTION WHEN others THEN IF NOT v_exists THEN {PLAIN} END IF;"),
        )

    def test_blocks_do_not_share_state(self):
        other = f"DO $$ BEGIN IF NOT v_exists THEN\n{PLAIN}\nEND IF; END; $$;"
        self.assert_guarded(f"{block()}\n{other}")


class RejectedGuardTests(GuardCase):
    def test_another_table(self):
        self.assert_open(
            block(name="v_name text := 'other';"),
            block(name="v_name text := 'Item';"),
            block(create='CREATE TABLE app."Item" (id int);'),
            block(create='CREATE TABLE app."ITEM" (id int);'),
            block(check=CHECK.replace("= v_name", "= v_name AND table_schema = 'other'")),
            block(create="CREATE TABLE item (id int);",
                  check=CHECK.replace("= v_name", "= v_name AND table_schema = 'app'")),
            block(create="CREATE TABLE db.app.item (id int);"),
            block(create="CREATE TEMP TABLE item (id int);"),
        )  # fmt: skip

    def test_other_conditions(self):
        for condition in (
            "v_exists",
            "mode = 'full'",
            "NOT mode",
            "NOT v_exists OR mode = 'full'",
            "(NOT v_exists OR mode = 'full')",
            "NOT (NOT v_exists)",
            "NOT (mode = 'full' AND NOT v_exists)",
            "(NOT v_exists) = (mode = 'full')",
            "NOT v_exists = mode",
            "mode BETWEEN false AND NOT v_exists",
            "CASE WHEN true THEN true ELSE NOT v_exists END",
            "mode = 'full' /* AND NOT v_exists */",
            "mode = ' AND NOT v_exists AND '",
            f"EXISTS ({QUERY})",
        ):
            self.assert_open(block(condition=condition))

    def test_other_queries(self):
        for query in (
            QUERY.replace("=", "<>"),
            QUERY.replace("=", "LIKE"),
            f"{QUERY} OR true",
            f"{QUERY} AND false",
            f"{QUERY} AND table_name = 'other'",
            f"{QUERY} AND table_type = 'VIEW'",
            f"{QUERY} AND table_schema = current_schema",
            f"{QUERY} LIMIT 0",
            QUERY.replace("information_schema.tables", "app.tables"),
            QUERY.replace("information_schema.tables", "information_schema.columns"),
            QUERY.replace("= v_name", "= unknown"),
            QUERY.replace("= v_name", "= E'item'"),
            QUERY.replace("WHERE table_name = v_name", "/* WHERE table_name = v_name */"),
        ):
            self.assert_open(block(check=f"SELECT EXISTS ({query}) INTO v_exists;"))
        self.assert_open(
            block(check=f"SELECT NOT EXISTS ({QUERY}) INTO v_exists;"),
            block(check=f"-- {CHECK}"),
            block(check=f"PERFORM '{QUERY}';"),
            block(check=""),
        )

    def test_changed_variables(self):
        for statement in (
            "v_exists := false;",
            "v_exists = false;",
            "v_name := 'other';",
            '"v_exists" := false;',
            "SELECT false INTO v_exists;",
            "EXECUTE 'SELECT false' INTO v_exists;",
            "GET DIAGNOSTICS v_exists = ROW_COUNT;",
            "CALL app.reset(v_exists);",
            "FOR v_exists IN SELECT false LOOP NULL; END LOOP;",
            "DECLARE v_exists boolean := false; BEGIN NULL; END;",
            CHECK,
        ):
            self.assert_open(block(between=statement), block(after=f"END IF; {statement}"))
        self.assert_open(block(check=f"v_name := 'other'; {CHECK}"))

    def test_unproven_declarations(self):
        self.assert_open(
            block(name="v_name text;"),
            block(name="v_name text := 'it' || 'em';"),
            block(name="v_name text := lower('item');"),
            block(name="v_name varchar(3) := 'item';"),
            block(name="v_name text := 'item'; v_name text := 'other';"),
            block(name="-- v_name text := 'item';"),
            block(name="table_type text := 'item';").replace("= v_name", "= table_type"),
            block(flag="v_exists text;"),
            block(flag=""),
        )

    def test_check_must_run_before_the_create(self):
        self.assert_open(
            block(check=f"IF other THEN {CHECK} END IF;"),
            block(check=f"FOR i IN 1..n LOOP {CHECK} END LOOP;"),
            block(check=f"BEGIN {CHECK} EXCEPTION WHEN others THEN NULL; END;"),
            block(check="", after=f"END IF; {CHECK}"),
        )

    def test_unreadable_blocks(self):
        self.assert_open(
            block(after=""),
            block().replace("$$;", "$$ LANGUAGE plperl;"),
            block(between="/* a /* b */ c */"),
            f"SELECT $x$ {block()} $x$;",
            f"/* {block()} */",
        )


class LimitTests(GuardCase):
    def test_oversized_block_is_open(self):
        with patch("octryx_code_intelligence.sql_guards.MAX_BLOCK_TOKENS", 20):
            self.assert_open(block())
            self.assert_guarded(block(create=SAFE))

    def test_deep_nesting_is_open(self):
        self.assert_open(block(condition="(" * 500 + "NOT v_exists" + ")" * 500))
        deep = f"{'BEGIN ' * 500}{PLAIN}{' END;' * 500}"
        self.assert_open(block(create=deep))


if __name__ == "__main__":
    unittest.main()
