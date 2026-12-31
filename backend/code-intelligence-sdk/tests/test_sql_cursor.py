"""Columns that a T-SQL cursor adds from literal VALUES rows are read; anything dynamic is not."""

import re
import unittest
from unittest.mock import patch

from octryx_code_intelligence.sql_cursor import cursor_alters

CONSTANTS = "DECLARE @s NVARCHAR(128) = 'app';\nDECLARE @t NVARCHAR(128) = 'item';\n"
VARIABLES = (
    "DECLARE @present BIT;\nDECLARE @mode NVARCHAR(50) = 'all';\nDECLARE @n NVARCHAR(128);\n"
    "DECLARE @d NVARCHAR(128);\nDECLARE @c NVARCHAR(MAX);\nDECLARE @desc NVARCHAR(MAX);\nDECLARE @sql NVARCHAR(MAX);\n"
)
ROWS = "('part','nvarchar(25)',' NOT NULL',null),\n  ('code','AS ((a+''-'')+b)','',null)"
CURSOR = f"DECLARE cur CURSOR FOR SELECT n,d,c,doc FROM (VALUES\n  {ROWS}\n) AS cols(n,d,c,doc);\n"
PREPARE = (
    "SELECT @present = CASE WHEN EXISTS (SELECT 1 FROM sys.tables WHERE name = @t) THEN 1 ELSE 0 END;\n"
    "IF @present = 0\nBEGIN\n  CREATE TABLE app.item (id INT);\nEND;\n"
)
SET = (
    "SET @sql = 'ALTER TABLE ' + QUOTENAME(@s) + '.' + QUOTENAME(@t) + ' ADD ' + QUOTENAME(@n)"
    " + ' ' + @d + ' ' + @c;"
)
LOOP = f"""OPEN cur;
FETCH NEXT FROM cur INTO @n,@d,@c,@desc;
WHILE @@FETCH_STATUS = 0
BEGIN
  IF NOT EXISTS (SELECT 1 FROM INFORMATION_SCHEMA.COLUMNS
    WHERE TABLE_SCHEMA = @s AND TABLE_NAME = @t AND COLUMN_NAME = @n)
  BEGIN
    {SET}
    EXEC sp_executesql @sql;
  END;
  FETCH NEXT FROM cur INTO @n,@d,@c,@desc;
END;
CLOSE cur;
DEALLOCATE cur;
"""
SCRIPT = CONSTANTS + VARIABLES + CURSOR + PREPARE + LOOP + "GO\n"
EXPECTED = [("app.item", ["part", "code"])]


def with_rows(rows):
    return SCRIPT.replace(ROWS, rows)


def found(text):
    """Return the table name and the column names of every recognized cursor."""
    return [
        (".".join(part.text for part in item.name), [column.name.text for column in item.columns])
        for item in cursor_alters(text)
    ]


class CursorCase(unittest.TestCase):
    def replaced(self, old, new, text=SCRIPT):
        self.assertIn(old, text)
        return text.replace(old, new)

    def assert_rejected(self, text):
        self.assertEqual(found(text), [])


class RecognitionTests(CursorCase):
    def test_columns_keep_the_lines_of_their_rows(self):
        text = "SELECT 1;\nGO\n" + SCRIPT
        (relation,) = cursor_alters(text)
        lines = text.splitlines()
        first, last = lines.index(CURSOR.splitlines()[0]) + 1, lines.index("DEALLOCATE cur;") + 1
        self.assertEqual((relation.kind, relation.start, relation.end), ("alter", first, last))
        self.assertEqual(
            [(column.name.text, column.start, column.end) for column in relation.columns],
            [("part", first + 1, first + 1), ("code", first + 2, first + 2)],
        )

    def test_a_row_may_span_lines(self):
        (relation,) = cursor_alters(with_rows("('a',\n'int',\n'', 'first; row')"))
        self.assertEqual(relation.columns[0].end - relation.columns[0].start, 2)

    def test_names_are_arbitrary_and_ignore_case(self):
        text = SCRIPT
        for old, new in (("@s", "@owner"), ("@t", "@target"), ("@n", "@col"), ("@d", "@typ"), ("@c", "@opts"),
                         ("@sql", "@stmt"), ("cur", "[My Cursor]"), ("cols", "v"), ("doc", "[note]")):  # fmt: skip
            text = re.sub(rf"(?<!\w){old}\b", new, text)
        self.assertEqual(found(text), EXPECTED)
        self.assertEqual(found(SCRIPT.replace("INTO @n,@d", "INTO @N,@D").replace("OPEN cur", "open CUR")), EXPECTED)

    def test_identifiers_are_exact(self):
        text = self.replaced("'item'", "N'Größe]'", with_rows("('Mixed Name','int','',null)"))
        (relation,) = cursor_alters(text)
        self.assertEqual([part.text for part in relation.name], ["app", "Größe]"])
        self.assertEqual(relation.columns[0].name, ("Mixed Name", "mixed name"))

    def test_column_order_follows_select_and_fetch(self):
        text = self.replaced("SELECT n,d,c,doc", "SELECT doc,c,d,n")
        self.assert_rejected(text)
        self.assertEqual(found(text.replace("INTO @n,@d,@c,@desc", "INTO @desc,@c,@d,@n")), EXPECTED)
        self.assertEqual(found(self.replaced("SELECT n,d,c,doc", "SELECT *")), EXPECTED)

    def test_accepted_spellings(self):
        for old, new in (
            (";", ""),
            ("CURSOR FOR", "CURSOR LOCAL FAST_FORWARD FOR"),
            ("EXEC sp_executesql", "EXECUTE sys.sp_executesql"),
            ("' ADD '", "N' ADD '"),
            ("SELECT 1 FROM INFORMATION_SCHEMA.COLUMNS", "select * from information_schema.columns"),
            ("@s NVARCHAR(128) = 'app';\nDECLARE @t", "@s SYSNAME = N'app', @t"),
            ("OPEN cur", "/* outer /* nested ' */ still */ -- it's\nOPEN cur"),
            ("+ @c;", "+ @c + ';';"),
            ("\n", "\r\n"),
        ):
            with self.subTest(old=old, new=new):
                self.assertEqual(found(self.replaced(old, new)), EXPECTED)

    def test_other_statements_are_allowed(self):
        for statement in (
            "PRINT @s;", "IF @s = 'app' PRINT 'x';", "IF @present = 1 RETURN;", "DROP TABLE IF EXISTS app.old",
            "IF @present = 0 CREATE TABLE app.item (id INT)", "BEGIN TRANSACTION;", "-- SET @s = 'x'\n",
            "INSERT INTO app.log VALUES (@s, 'SET @t = 1');",
        ):  # fmt: skip
            with self.subTest(statement=statement):
                self.assertEqual(found(self.replaced("OPEN cur", f"{statement}\nOPEN cur")), EXPECTED)

    def test_batches_are_separate(self):
        self.assertEqual(found(SCRIPT + "go 2 -- again\n" + SCRIPT), EXPECTED * 2)
        self.assertEqual(found("SET @s = 'x';\nGO\n" + SCRIPT), EXPECTED)
        for split in ("DECLARE @present", "DECLARE cur", "OPEN cur"):
            with self.subTest(split=split):
                self.assert_rejected(self.replaced(split, f"GO\n{split}"))
        self.assertEqual(found(self.replaced("OPEN cur", "/*\nGO\n*/ PRINT '\nGO\n';\nOPEN cur")), EXPECTED)

    def test_a_cursor_name_can_be_reused(self):
        second = CURSOR.replace(ROWS, "('extra','int','',null)") + LOOP
        self.assertEqual(found(self.replaced("GO\n", second)), [*EXPECTED, ("app.item", ["extra"])])

    def test_safe_types_and_options(self):
        for kind in ("INT", "[int]", "decimal(10, 2)", "varchar(max)", "varbinary(8000)",
            "datetime2(7)", "float", "bit",
                     "uniqueidentifier", "nchar", "time(0)"):  # fmt: skip
            for options in ("", "NOT NULL", " null "):
                with self.subTest(kind=kind, options=options):
                    self.assertEqual(found(with_rows(f"('a','{kind}','{options}',null)")), [("app.item", ["a"])])

    def test_simple_computed_columns(self):
        for expression in ("(a+b*2)", "left(a, 10)", "(CONVERT(varchar(10), [day], 120)+'-')", "cast(a AS int) % 7"):
            for options in ("", "PERSISTED", "PERSISTED NOT NULL"):
                with self.subTest(expression=expression, options=options):
                    kind = f"AS {expression}".replace("'", "''")
                    self.assertEqual(found(with_rows(f"('a','{kind}','{options}',null)")), [("app.item", ["a"])])

    def test_null_makes_the_statement_null_so_the_row_adds_nothing(self):
        for row in ("(null,'int','',null)", "('a',null,'',null)", "('a','int',null,null)"):
            with self.subTest(row=row):
                self.assertEqual(found(with_rows(f"{row}, ('b','int','',null)")), [("app.item", ["b"])])
                self.assertEqual(found(with_rows(row)), [])

    def test_a_repeated_column_is_added_once(self):
        self.assertEqual(found(with_rows(f"{ROWS}, ('PART','int','',null)")), EXPECTED)


class RejectionTests(CursorCase):
    def test_writes_to_a_constant(self):
        for statement in (
            "SET @s = 'x';", "SET @S += 'x';", "SELECT @t = name FROM sys.tables;", "SELECT @present = 1, @t = 'x';",
            "SELECT TOP (1) @s = name FROM sys.schemas;", "UPDATE app.log SET @s = name = 'x';",
            "EXEC app.find @s OUTPUT;", "EXEC app.find @value = @t OUT;", "EXEC @s = app.find;",
            "FETCH NEXT FROM other INTO @mode, @t;", "IF @present = 1 SET @t = 'x';",
        ):  # fmt: skip
            for marker in ("DECLARE cur", "OPEN cur", "GO\n"):
                with self.subTest(statement=statement, marker=marker):
                    self.assert_rejected(self.replaced(marker, f"{statement}\n{marker}"))

    def test_declarations_without_a_usable_constant(self):
        for value in (
            "@s NVARCHAR(128)", "@s NVARCHAR(128) = DB_NAME()",
                "@s NVARCHAR(128) = 'a' + 'pp'", "@s NVARCHAR(2) = 'app'",
            "@s NVARCHAR = 'app'", "@s INT = '1'", "@s CHAR(9) = 'app'",
                "@s NVARCHAR(9) = ''", "@s NVARCHAR(9) = '$(S)'",
            "@s NVARCHAR(9) = 'é'", "@s VARCHAR(9) = N'é'", "@s NVARCHAR(9) = \"app\"", "@s NVARCHAR(9) = 'a\\b'",
            "@s NVARCHAR(9) = 'app'; DECLARE @s NVARCHAR(9) = 'x'", f"@s NVARCHAR(MAX) = '{'x' * 129}'", "@other INT",
        ):  # fmt: skip
            with self.subTest(value=value):
                self.assert_rejected(self.replaced("@s NVARCHAR(128) = 'app'", value))

    def test_declarations_on_another_path(self):
        declaration = "DECLARE @s NVARCHAR(128) = 'app';"
        for new in (f"IF 1 = 0 {declaration}", f"IF 1 = 0 BEGIN {declaration} END;"):
            with self.subTest(new=new):
                self.assert_rejected(self.replaced(declaration, new))
        self.assert_rejected(self.replaced(declaration, "").replace("GO\n", f"{declaration}\nGO\n"))

    def test_code_that_does_not_run(self):
        for text in (
            f"/* {SCRIPT} */", "PRINT '" + SCRIPT.replace("'", "''") + "';", "RETURN;\n" + SCRIPT,
            "CREATE PROCEDURE app.p AS\n" + SCRIPT, "CREATE OR ALTER PROC app.p AS\n" + SCRIPT,
            "SET NOEXEC ON;\n" + SCRIPT, "GOTO done;\n" + SCRIPT,
            self.replaced("GO\n", "/* open"), self.replaced("GO\n", "PRINT 'x"),
            self.replaced("OPEN cur", "RETURN;\nOPEN cur"), self.replaced("OPEN cur", "IF @present = 1 OPEN cur"),
        ):  # fmt: skip
            with self.subTest(text=text[:40]):
                self.assert_rejected(text)

    def test_truncated_values(self):
        for old, new in (
            ("@n NVARCHAR(128)", "@n NVARCHAR(3)"),
                ("@d NVARCHAR(128)", "@d NVARCHAR(5)"), ("@c NVARCHAR(MAX)", "@c NVARCHAR"),
            ("@sql NVARCHAR(MAX)", "@sql NVARCHAR(40)"), ("@sql NVARCHAR(MAX)", "@sql VARCHAR(MAX)"),
            ("@desc NVARCHAR(MAX)", "@desc INT"), ("DECLARE @d NVARCHAR(128);", ""),
        ):  # fmt: skip
            with self.subTest(new=new):
                self.assert_rejected(self.replaced(old, new))

    def test_dynamic_or_malformed_rows(self):
        for row in (
            "(@s,'int','',null)", "('a'+'b','int','',null)", "(lower('A'),'int','',null)", "('','int','',null)",
            "('a','int','')", "('a','int','',null,null)", "('a','int','',(SELECT 1))", "(\"a\",'int','',null)",
            "('$(name)','int','',null)", "('é','int','',null)", "('a ','int','',null)",
        ):  # fmt: skip
            with self.subTest(row=row):
                self.assert_rejected(with_rows(f"('ok','int','',null), {row}"))

    def test_unsafe_fragments(self):
        for kind in (
            "", "status", "app.status", "int, x int", "int; DROP TABLE t", "int -- x", "int /* x */", "int(4)",
            "varchar(0)", "varchar(8001)", "nvarchar(4001)", "char(max)", "decimal(5,6)", "decimal(39)", "time(8)",
            "varchar(10,2)", "int IDENTITY", "int REFERENCES t", "AS", "AS (run(a))",
                "AS (a", "AS (a))", "AS (SELECT 1)",
            "AS (a); DROP TABLE t", "AS (a), x int", "AS (left(a, b))", "AS (convert(status, a))", "AS (@a)",
            "AS " + "(" * 40 + "a" + ")" * 40,
        ):  # fmt: skip
            with self.subTest(kind=kind):
                self.assert_rejected(with_rows(f"('ok','int','',null), ('a','{kind}','',null)"))
        for options in (
            ", x int",
            "; DROP TABLE t",
            "-- x",
            "DEFAULT run()",
            "REFERENCES t",
            "NOT",
            "NULL NULL",
            "PERSISTED",
        ):
            with self.subTest(options=options):
                self.assert_rejected(with_rows(f"('a','int','{options}',null)"))
        self.assert_rejected(with_rows("('a','AS (b)','NOT NULL',null)"))

    def test_other_templates(self):
        for old, new in (
            ("ALTER TABLE", "ALTER VIEW"), ("' ADD '", "' DROP COLUMN '"), ("' ADD '", "' ADD COLUMN '"),
            ("QUOTENAME(@s)", "@s"), ("QUOTENAME(@s)", "QUOTENAME(@t)"), ("QUOTENAME(@n)", "@n"),
            ("QUOTENAME(@n)", "QUOTENAME(@desc)"), ("@d + ' ' + @c", "@c + ' ' + @d"), ("+ @c;", "+ @mode;"),
            ("+ @c;", "+ @d;"), ("+ @c;", "+ @c + '; DROP TABLE t';"), ("+ @c;", "+ ISNULL(@c, '');"),
            ("+ ' ' + @d", "+ ' -- ' + @d"), ("SET @sql =", "SET @sql +="), ("SET @sql =", "SET @mode ="),
        ):  # fmt: skip
            with self.subTest(old=old, new=new):
                self.assert_rejected(SCRIPT.replace(SET, self.replaced(old, new, SET)))

    def test_other_loop_shapes(self):
        for old, new in (
            ("NOT EXISTS", "EXISTS"), ("INFORMATION_SCHEMA.COLUMNS", "app.COLUMNS"), ("TABLE_SCHEMA = @s AND ", ""),
            ("TABLE_SCHEMA = @s", "TABLE_SCHEMA = @t"), ("COLUMN_NAME = @n", "COLUMN_NAME = @d"),
            ("COLUMN_NAME = @n", "COLUMN_NAME = @n OR 1 = 1"), ("@@FETCH_STATUS = 0", "@@FETCH_STATUS = -1"),
            ("sp_executesql @sql", "sp_executesql @mode"), ("sp_executesql @sql", "sp_executesql @sql, N'@x INT', 1"),
            ("sp_executesql @sql", "app.sp_executesql @sql"), ("EXEC sp_", "SET @sql = 'x'; EXEC sp_"),
            ("OPEN cur", "OPEN other"), ("OPEN cur", "FETCH NEXT FROM cur INTO @mode;\nOPEN cur"),
            ("OPEN cur;", "OPEN cur; BREAK;"), ("CLOSE cur", "CLOSE other"), ("DEALLOCATE cur;", ""),
            ("  FETCH NEXT FROM cur INTO @n,@d", "  FETCH NEXT FROM cur INTO @d,@n"), ("INTO @n,@d,", "INTO @n,@n,"),
            ("@c,@desc;", "@c;"), ("@c,@desc;", "@c,@s;"), ("FETCH NEXT", "FETCH LAST"),
            ("cols(n,d,c,doc);", "cols(n,d,c,doc) WHERE n <> 'part';"), ("cols(n,d,c,doc)", "cols(n,d,c,n)"),
            ("SELECT n,d,c,doc", "SELECT TOP 1 n,d,c,doc"), ("SELECT n,d", "SELECT n,missing"),
        ):  # fmt: skip
            with self.subTest(old=old, new=new):
                self.assert_rejected(self.replaced(old, new))

    def test_a_rejected_cursor_does_not_hide_another(self):
        self.assertEqual(found(with_rows("('a','status','',null)") + SCRIPT), EXPECTED)


class LimitTests(CursorCase):
    def test_limits_are_reported(self):
        for limit in ("sql_cursor_tokens.MAX_STATEMENT_TOKENS", "sql_cursor.MAX_CURSOR_ROWS"):
            calls = []
            with self.subTest(limit=limit), patch(f"octryx_code_intelligence.{limit}", 1):
                self.assertEqual(list(cursor_alters(SCRIPT, on_limit=lambda: calls.append(True))), [])
                self.assertEqual(calls, [True])
                self.assert_rejected(SCRIPT)

    def test_a_long_batch_without_a_cursor_is_not_reported(self):
        calls = []
        tokens = "octryx_code_intelligence.sql_cursor_tokens.MAX_STATEMENT_TOKENS"
        with patch(tokens, 600):
            text = "INSERT INTO t VALUES (1);\n" * 100 + "GO\n" + SCRIPT
            self.assertEqual(len(list(cursor_alters(text, on_limit=lambda: calls.append(True)))), 1)
        self.assertEqual(calls, [])


if __name__ == "__main__":
    unittest.main()
