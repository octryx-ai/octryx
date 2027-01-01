"""Whether a file's change is purely mechanical, so a review may leave it out of the diff it shows; the rules are strict
because this hides code from the reviewer."""

from __future__ import annotations

import ast
import io
import json
import re
import tokenize
from pathlib import PurePosixPath
from typing import Protocol

# Without Rust, PHP and Scala: a plain string or markup may span lines there, so a line never tells code from text.
WHITESPACE_FREE = frozenset({
    ".json", ".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx", ".dart", ".java", ".kt", ".kts", ".go", ".c", ".h",
    ".cc", ".cpp", ".hpp", ".cs", ".swift", ".css", ".scss"})
# What can open a literal over several lines, or continue a line: whitespace anywhere in such a file may be content.
_MULTILINE = re.compile(r"""`|\"{3}|'{3}|@\$*"|R"|\#/|\\[ \t\r]*$""", re.MULTILINE)
_MULTILINE_OF = {
    **dict.fromkeys((".js", ".jsx", ".mjs", ".cjs", ".tsx"), re.compile(r"<\s*/|/\s*>")),  # JSX text and attributes
    **dict.fromkeys((".css", ".scss"), re.compile("--")),  # custom properties keep their whitespace
    ".go": re.compile(r"//(?:go:|line|export|extern)"),  # directives count in the first column only
    ".java": re.compile(r"\\u+0022"),  # an escaped quote opens a text block too
}
# A line with one of these may hold a string, a regular expression, a comment or a preprocessor text.
_LITERAL = re.compile(r"""["'/\\#]""")
_CODING = re.compile(r"^[ \t\f]*#.*?coding[:=][ \t]*([-\w.]+)")
_LAYOUT_TOKENS = frozenset({tokenize.OP, tokenize.NL, tokenize.NEWLINE, tokenize.INDENT, tokenize.DEDENT,
                            tokenize.ENDMARKER})


class ChangeSource(Protocol):
    """One change between two fixed revisions, read by the host. ``None`` always means "could not be read" and never
    "no difference": the change then counts as not mechanical."""

    async def exact_renames(self, old: str, path: str) -> frozenset[tuple[str, str]] | None:
        """The (old, new) pairs among these two paths whose content is identical."""

    async def diff(self, path: str, *, ignore_whitespace: bool) -> str | None:
        """The diff of the path without line ending changes; with ``ignore_whitespace`` also without changes of
        whitespace and blank lines. Changes of the file mode stay in it."""

    async def before(self, path: str) -> str | None:
        """The text of the path in the base revision."""

    async def after(self, path: str) -> str | None:
        """The text of the path in the changed revision."""


def exact_renames(records: str) -> frozenset[tuple[str, str]] | None:
    """Parse git diff --name-status -z output without interpreting quotes or whitespace in paths."""
    if not records:
        return frozenset()
    if not records.endswith("\0") or "\ufffd" in records:
        return None
    fields = iter(records[:-1].split("\0"))
    pairs = set()
    for status in fields:
        old = next(fields, None)
        if not old or not status:
            return None
        if status.startswith(("R", "C")):
            new = next(fields, None)
            if not new:
                return None
            if status == "R100":
                pairs.add((old, new))
        elif status not in {"A", "D", "M", "T", "U", "X", "B"}:
            return None
    return frozenset(pairs)


def same_python_tree(before: str, after: str) -> bool:
    """Whether both texts parse to the same syntax tree and carry the same comments at the same code. Any comment may
    steer a tool (``# nosec``, ``# pylint: disable``), so a changed one always counts as a change."""
    if not (_reads_as_utf8(before) and _reads_as_utf8(after)):
        return False
    try:
        return (_comments(before) == _comments(after)
                and ast.dump(ast.parse(before)) == ast.dump(ast.parse(after)))
    except (SyntaxError, ValueError, tokenize.TokenError, RecursionError):
        return False


def _reads_as_utf8(text: str) -> bool:
    declared = [match[1] for line in text.split("\n")[:2] if (match := _CODING.match(line))]
    return all(name.lower().replace("_", "-") in ("utf-8", "utf8") for name in declared)


def _comments(text: str) -> list[tuple[str, int, int]]:
    """Each comment with the number of names and literals before it and on its line; formatting keeps the first."""
    found, before, on_line, row = [], 0, 0, 0
    for token in tokenize.generate_tokens(io.StringIO(text).readline):
        if token.type in _LAYOUT_TOKENS:
            continue
        if token.end[0] != row:
            row, on_line = token.end[0], 0
        if token.type == tokenize.COMMENT:
            found.append((token.string, before, on_line))
        else:
            before, on_line = before + 1, on_line + 1
    return found


def _same_json(before: str, after: str) -> bool:
    try:
        return json.loads(before, object_pairs_hook=tuple) == json.loads(after, object_pairs_hook=tuple)
    except (ValueError, RecursionError):
        return False


def _same_layout(before: str, after: str, suffix: str) -> bool:
    """Whether the lines pair up and differ only in indentation, trailing blanks or, on a line that cannot hold a
    literal, in the width of a gap. A gap never appears or vanishes: that can join or split tokens."""
    marks = [_MULTILINE, *([_MULTILINE_OF[suffix]] if suffix in _MULTILINE_OF else [])]
    if any(mark.search(text) for mark in marks for text in (before, after)):
        return False
    old_lines, new_lines = before.split("\n"), after.split("\n")
    if len(old_lines) != len(new_lines):
        return False
    for old, new in zip(old_lines, new_lines, strict=True):
        old, new = old.removesuffix("\r").strip(" \t"), new.removesuffix("\r").strip(" \t")
        if old != new and (_LITERAL.search(old) or re.split(r"[ \t]+", old) != re.split(r"[ \t]+", new)):
            return False
    return True


async def _texts(source: ChangeSource, path: str) -> tuple[str, str] | None:
    before, after = await source.before(path), await source.after(path)
    # U+FFFD stands for bytes that did not decode: two different ones would look the same.
    if before is None or after is None or "\ufffd" in before or "\ufffd" in after:
        return None
    return before, after


async def _whitespace_only(source: ChangeSource, path: str, suffix: str) -> bool:
    diff = await source.diff(path, ignore_whitespace=True)
    if diff is None or diff.strip():
        return False
    texts = await _texts(source, path)
    if texts is None:
        return False
    return _same_json(*texts) if suffix == ".json" else _same_layout(*texts, suffix)


async def mechanical_reason(source: ChangeSource, path: str, *, old: str = "") -> str:
    """Why the change of ``path`` (renamed from ``old``) is mechanical; empty when a reviewer has to see it."""
    if old:
        renames = await source.exact_renames(old, path)
        return f"renamed from {old} without a change" if renames and (old, path) in renames else ""
    diff = await source.diff(path, ignore_whitespace=False)
    if diff is None:
        return ""
    if not diff.strip():
        return "line endings only"
    suffix = PurePosixPath(path).suffix.lower()
    if suffix in WHITESPACE_FREE:
        return "whitespace only" if await _whitespace_only(source, path, suffix) else ""
    if path.endswith(".py"):
        texts = await _texts(source, path)
        if texts is not None and same_python_tree(*texts):
            return "same Python syntax tree (formatting only)"
    return ""


__all__ = ["WHITESPACE_FREE", "ChangeSource", "exact_renames", "mechanical_reason", "same_python_tree"]
