"""The mechanical change decision on a host's answers, without git."""

from __future__ import annotations

import unittest
from dataclasses import dataclass

from octryx_review.mechanical import mechanical_reason, same_python_tree

SAME_TREE = "same Python syntax tree (formatting only)"


@dataclass
class Source:
    plain: str | None = "a difference"
    without_whitespace: str | None = "a difference"
    old_text: str | None = None
    new_text: str | None = None
    renames: frozenset[tuple[str, str]] | None = None

    async def exact_renames(self, old: str, path: str) -> frozenset[tuple[str, str]] | None:
        return self.renames

    async def diff(self, path: str, *, ignore_whitespace: bool) -> str | None:
        return self.without_whitespace if ignore_whitespace else self.plain

    async def before(self, path: str) -> str | None:
        return self.old_text

    async def after(self, path: str) -> str | None:
        return self.new_text


class MechanicalReasonTest(unittest.IsolatedAsyncioTestCase):
    async def check(self, expected: str, path: str, source: Source, old: str = "") -> None:
        self.assertEqual(await mechanical_reason(source, path, old=old), expected)

    async def test_an_empty_diff_is_line_endings_only(self):
        await self.check("line endings only", "ci.yaml", Source(plain="\n"))

    async def test_whitespace_counts_only_where_the_language_ignores_it(self):
        source = Source(without_whitespace="", old_text="let a = 1;\n", new_text="  let  a = 1;\n")
        await self.check("whitespace only", "web/Cart.TS", source)
        for path in ("deploy/app.yaml", "Makefile", "a.rs", "a.php", "a.scala"):
            await self.check("", path, source)
        # The host's own diff still decides about what the texts do not show, such as the file mode.
        await self.check("", "web/cart.ts", Source(old_text="a\n", new_text=" a\n"))

    async def whitespace(self, expected: bool, path: str, before: str, after: str) -> None:
        for old, new in ((before, after), (after, before)):
            with self.subTest(path=path, old=old, new=new):
                await self.check("whitespace only" if expected else "", path,
                                 Source(without_whitespace="", old_text=old, new_text=new))

    async def test_indentation_and_trailing_blanks_are_whitespace_only(self):
        await self.whitespace(True, "a.ts", 'if (a) {\n  b(" ");\n}\n', 'if (a) {\n\tb(" ");  \r\n}\n')
        await self.whitespace(True, "a.go", "x := 1 // one\n", "\tx := 1 // one\n")
        await self.whitespace(True, "a.css", "a {\n color: red;\n}\n", "a {\n  color:  red;\n}\n")

    async def test_whitespace_in_a_literal_is_a_change(self):
        for before, after in (('s = " ";\n', 's = "";\n'), ('r = "role admin";\n', 'r = "roleadmin";\n'),
                              ('s = "a b";\n', 's = "a  b";\n'), ("s = 'a b';\n", "s = 'a  b';\n"),
                              ("r = /a b/;\n", "r = /a  b/;\n"), ("s = `\n a\n`;\n", "s = `\n  a\n`;\n"),
                              ('s = "a\\\n b";\n', 's = "a\\\n  b";\n')):
            await self.whitespace(False, "a.ts", before, after)
        for path in ("a.java", "a.kt", "a.swift", "a.cs", "a.dart"):
            await self.whitespace(False, path, 's = """\n a\n""";\n', 's = """\n  a\n""";\n')
        await self.whitespace(False, "a.dart", "s = '''\n a\n''';\n", "s = '''\n  a\n''';\n")
        await self.whitespace(False, "a.cs", 's = @"\n a";\n', 's = @"\n  a";\n')
        await self.whitespace(False, "a.cpp", 's = R"(\n a)";\n', 's = R"(\n  a)";\n')
        await self.whitespace(False, "a.tsx", "<p>\n a b\n</p>\n", "<p>\n a  b\n</p>\n")
        await self.whitespace(False, "a.js", '<p title="a\n b" />\n', '<p title="a\n  b" />\n')
        await self.whitespace(False, "a.css", "a { --x: a b; }\n", "a { --x: a  b; }\n")

    async def test_whitespace_that_joins_tokens_or_moves_lines_is_a_change(self):
        await self.whitespace(False, "a.ts", "return x;\n", "returnx;\n")
        await self.whitespace(False, "a.ts", "a + +b;\n", "a ++b;\n")
        await self.whitespace(False, "a.go", "// +build linux\n\npackage a\n", "// +build linux\npackage a\n")
        await self.whitespace(False, "a.go", "//go:noinline\n", " //go:noinline\n")
        await self.whitespace(False, "a.ts", "a b\n", "a\u00a0b\n")

    async def test_json_is_compared_by_its_values(self):
        await self.whitespace(True, "a.json", '{"a": [1, "x y"]}\n', '{ "a":[1,"x y"] }\n')
        await self.whitespace(False, "a.json", '{"a": "x y"}\n', '{"a": "xy"}\n')
        await self.whitespace(False, "a.json", '{"a": "x y", "a": 1}\n', '{"a": "xy", "a": 1}\n')
        await self.whitespace(False, "a.json", '{"a": 1} // c\n', '{"a":  1} // c\n')

    async def test_python_needs_the_same_tree(self):
        await self.check(SAME_TREE, "a.py", Source(old_text="f(1,2)  # why\n", new_text="f(1, 2)  # why\n"))
        await self.check("", "a.py", Source(old_text="f(1)\n", new_text="f(2)\n", without_whitespace=""))

    async def test_bytes_that_did_not_decode_are_never_compared(self):
        await self.check("", "a.py", Source(old_text="x = '\ufffd'\n", new_text="x =  '\ufffd'\n"))
        await self.whitespace(False, "a.ts", "\ufffd\n", " \ufffd\n")
        await self.whitespace(False, "a.json", '["\ufffd"]\n', '[ "\ufffd"]\n')

    async def test_a_rename_needs_exactly_this_pair(self):
        renamed = Source(renames=frozenset({("old.py", "new.py")}))
        await self.check("renamed from old.py without a change", "new.py", renamed, old="old.py")
        await self.check("", "old.py", renamed, old="new.py")
        # A renamed and changed file is never judged by its diff alone.
        await self.check("", "new.py", Source(plain="", renames=frozenset()), old="old.py")

    async def test_what_the_host_could_not_read_is_never_mechanical(self):
        await self.check("", "ci.yaml", Source(plain=None))
        await self.check("", "web/cart.ts", Source(without_whitespace=None))
        await self.check("", "new.py", Source(plain="", renames=None), old="old.py")
        await self.check("", "a.py", Source(old_text=None, new_text=""))
        await self.check("", "a.py", Source(old_text="", new_text=None))


class SamePythonTreeTest(unittest.TestCase):
    def test_indentation_that_moves_a_statement_is_a_change(self):
        self.assertFalse(same_python_tree("if a:\n    b()\n    c()\n", "if a:\n    b()\nc()\n"))

    def test_a_changed_comment_is_a_change_because_it_may_steer_a_tool(self):
        for comment in ("# noqa: F401", "# type: ignore", "# pragma: no cover", "# nosec", "# ruff: noqa",
                        "# pyright: ignore", "# mypy: ignore-errors", "# pylint: disable=all", "# some-new-tool off"):
            for before, after in (("import os\n", f"import os  {comment}\n"), ("x = 1\n", f"{comment}\nx = 1\n")):
                self.assertFalse(same_python_tree(before, after), comment)
                self.assertFalse(same_python_tree(after, before), comment)

    def test_a_comment_stays_at_its_code(self):
        self.assertFalse(same_python_tree("a = 1  # nosec\nb = 1\n", "a = 1\nb = 1  # nosec\n"))
        self.assertFalse(same_python_tree("# fmt: off\na = 1\nb = 1\n", "a = 1\n# fmt: off\nb = 1\n"))
        self.assertFalse(same_python_tree("f(a, b)  # nosec\n", "f(\n    a, b\n)  # nosec\n"))
        self.assertTrue(same_python_tree("# why\nx = f(a,'b')  # c\n", '# why\n\nx = f(a, "b")  # c\n'))
        self.assertTrue(same_python_tree("x = '# no comment'\n", 'x = "# no comment"\n'))

    def test_another_encoding_is_a_change(self):
        latin, utf8 = "# -*- coding: latin-1 -*-\n", "# coding: utf-8\n"
        self.assertFalse(same_python_tree(f"{latin}f(1,2)\n", f"{latin}f(1, 2)\n"))
        self.assertTrue(same_python_tree(f"{utf8}f(1,2)\n", f"{utf8}f(1, 2)\n"))

    def test_text_that_does_not_parse_is_a_change(self):
        self.assertFalse(same_python_tree("def broken(:\n", "def broken(:\n"))
        self.assertFalse(same_python_tree("x = 1\n", "x = 1\0\n"))


if __name__ == "__main__":
    unittest.main()
