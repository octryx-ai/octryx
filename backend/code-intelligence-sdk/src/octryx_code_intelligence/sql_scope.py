"""Qualify SQL declarations with the schema that a static PostgreSQL ``SET search_path`` selects.

Only a statement that names exactly one schema opens a scope, or a schema that the caller states for
the start of the text. Everything else that can change the search path closes it, and names outside a
scope stay as written. A scope covers whole lines after its statement, because declarations carry
line numbers only.
"""

from __future__ import annotations

import re
from bisect import bisect_right
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import replace
from typing import NamedTuple

from .sql_ddl import Index, Relation
from .sql_tokens import Identifier, Lines, Name, Token, read_identifier

_FLAGS = re.DOTALL | re.IGNORECASE
_WORD = r"[^\W\d][\w$]*"
_QUOTED = r'"[^"]*+(?:""[^"]*+)*+"'

_MENTION = re.compile("search_path", re.IGNORECASE)
_LEXEME = re.compile(
    r"(?P<comment>--[^\n]*|/\*)"
    r"|(?<![\w$])E'(?:[^'\\]++|\\.|'')*+'?"
    r"|'[^']*+(?:''[^']*+)*+'?"
    rf"|{_QUOTED}?"
    r"|(?<![\w$])\$(?P<tag>(?:[^\W\d]\w*)?)\$"
    r"|(?P<meta>\\[^\n]*)"
    r"|(?P<stop>;)",
    _FLAGS,
)
_COMMENT_EDGE = re.compile(r"/\*|\*/")
_COPY_INPUT = re.compile(r"\\?COPY\b.*\bFROM\s+STDIN\b", _FLAGS)
_COPY_END = re.compile(r"^\\\.", re.MULTILINE)

_ASSIGNMENT = re.compile(
    rf"SET\s+(?:SESSION\s+)?search_path\b\s*(?:=|TO\b)\s*(?P<schema>{_WORD}|{_QUOTED}|'[^'\",\\\s]+')", _FLAGS
)
_SIMPLE_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_$]{0,62}")  # PostgreSQL cuts longer names.
_NOT_SCHEMAS = frozenset("default user current_user session_user current_role".split())
# ``CREATE SCHEMA name CREATE TABLE ...`` creates its elements in the new schema.
_SCHEMA_ELEMENTS = re.compile(r"CREATE\s+SCHEMA\b.*\bCREATE\b", _FLAGS)
# These may name search_path, but only for a function, another session or as plain text.
_UNAFFECTED = re.compile(
    r"(?:CREATE(?:\s+OR\s+REPLACE)?|ALTER)\s+(?:FUNCTION|PROCEDURE|ROUTINE|ROLE|USER|DATABASE|SYSTEM)\b"
    r"|COMMENT\s+ON\b"
    r"|\\(?:copy|echo|pset|qecho|restrict|set|timing|unrestrict|unset)\b",
    _FLAGS,
)
_CHANGES = re.compile(
    r"search_path"
    r"|\bset_config\s*\(\s*+(?!')"
    r"|\bSET\s+(?:(?:SESSION|LOCAL)\s+)?SCHEMA\s*'"
    r"|\A(?:SET\s+(?:(?:SESSION|LOCAL)\s+)?SCHEMA|ROLLBACK|ABORT|PREPARE\s+TRANSACTION)\b"
    r"|\b(?:RESET|DISCARD)\s+ALL\b"
    r"|\A\\"  # Other psql commands reconnect, include files or run statements conditionally.
    r"|\A/\*",  # The reader and PostgreSQL disagree about the end of an unclosed nested comment.
    _FLAGS,
)
# Temporary relations live outside the search path and hide a relation of the same name.
_TEMPORARY = re.compile(
    r"\b(?:CREATE\s+(?:OR\s+REPLACE\s+)?(?:(?:GLOBAL|LOCAL)\s+)?|INTO\s+)TEMP(?:ORARY)?\s+(?:RECURSIVE\s+)?"
    rf"(?:(?:TABLE|VIEW)\s+)?(?:IF\s+NOT\s+EXISTS\s+)?(?P<name>{_WORD}|{_QUOTED})",
    _FLAGS,
)


class _Statement(NamedTuple):
    start: int
    end: int
    code: str  # Without comments.
    closed: bool  # Ended by a semicolon.


class FileLabels(frozenset[str]):
    """The dialect labels of one file, with the relation names whose schema is uncertain in it."""

    closed: frozenset[tuple[str, ...]] = frozenset()


def is_uncertain(
    labels: Mapping[str, frozenset[str]], path: str, keys: tuple[str, ...], candidates: Iterable[str]
) -> bool:
    """Tell whether a lost search path hides the schema of a name in ``path`` or in a candidate file."""

    def closed(file: str) -> bool:
        found = labels.get(file)
        return isinstance(found, FileLabels) and keys in found.closed

    if closed(path):
        return True
    if len(keys) != 1:
        return False
    source = labels.get(path, frozenset())
    # A file of another dialect is no candidate, so it cannot make the name uncertain.
    return any(
        closed(file) and not (len(source) == len(labels[file]) == 1 and source != labels[file]) for file in candidates
    )


class _Scopes:
    """The schema of every line, as sorted lines at which it changes."""

    def __init__(self, initial: Identifier | None) -> None:
        self._lines: list[int] = [1] if initial else []
        self._schemas: list[Identifier | None] = [initial] if initial else []
        # The line of the first statement that selects a schema. An initial schema applies from line 1.
        self.opened: int | None = 1 if initial else None

    @property
    def current(self) -> Identifier | None:
        return self._schemas[-1] if self._schemas else None

    def add(self, first: int, last: int, schema: Identifier | None) -> None:
        """Leave the lines of a statement without a schema and apply ``schema`` after them."""
        while self._lines and self._lines[-1] >= first:
            self._lines.pop()
            self._schemas.pop()
        if self.current is not None:
            self._append(first, None)
        if schema is not None:
            self._append(last + 1, schema)
            if self.opened is None:
                self.opened = first

    def at(self, line: int) -> Identifier | None:
        index = bisect_right(self._lines, line) - 1
        return self._schemas[index] if index >= 0 else None

    def _append(self, line: int, schema: Identifier | None) -> None:
        self._lines.append(line)
        self._schemas.append(schema)


def qualify_ddl(
    text: str,
    items: Iterable[Relation | Index],
    *,
    on_schema: Callable[[], None] | None = None,
    closed: set[tuple[str, ...]] | None = None,
    default_schema: str | None = None,
) -> Iterator[Relation | Index]:
    """Yield the declarations of ``text`` with unqualified relation names completed where they are certain.

    ``items`` carry line numbers of ``text``. They are not modified, and their order is kept.
    Once all are read, ``closed`` holds the keys that must not be matched with other files: names left
    unqualified after the first scope opened, and completed names of a table declared that way.
    ``default_schema`` opens a scope at the first line. It is not restored once the scope is closed.
    """
    initial = None if default_schema is None else read_default_schema(default_schema)
    if initial is None and not _MENTION.search(text):
        yield from items
        return
    scopes = _read_scopes(text, on_schema, initial)
    temporary = {name.key for match in _TEMPORARY.finditer(text) if (name := _identifier(match["name"]))}
    declared: set[str] = set()
    completed: set[tuple[str, ...]] = set()
    for item in items:
        schema = scopes.at(item.start)
        result = item if schema is None else _qualify(item, schema, temporary)
        if closed is not None and scopes.opened is not None and item.start >= scopes.opened:
            for written, name in zip(_names(item), _names(result), strict=True):
                if len(written) == 1:
                    (closed if len(name) == 1 else completed).add(tuple(part.key for part in name))
            if isinstance(result, Relation) and result.kind != "alter" and len(result.name) == 1:
                declared.add(result.name[0].key)
        yield result
    if closed is not None:
        closed.update(keys for keys in completed if keys[-1] in declared)


def _names(item: Relation | Index) -> list[Name]:
    """Return the relation names of a declaration."""
    if isinstance(item, Index):
        return [item.table]
    targets = (key.target for key in item.foreign_keys)
    return [item.name, *targets, *(index.table for index in item.indexes), *item.like_sources]


def _qualify(item: Relation | Index, schema: Identifier, temporary: set[str]) -> Relation | Index:
    def complete(name: Name) -> Name:
        return (schema, *name) if len(name) == 1 and name[0].key not in temporary else name

    # An index always lives in the schema of its table, so its own name stays as written.
    if isinstance(item, Index):
        return replace(item, table=complete(item.table))
    return replace(
        item,
        name=complete(item.name),
        foreign_keys=[replace(key, target=complete(key.target)) for key in item.foreign_keys],
        indexes=[replace(index, table=complete(index.table)) for index in item.indexes],
        like_sources=tuple(map(complete, item.like_sources)),
    )


def _read_scopes(text: str, on_schema: Callable[[], None] | None, initial: Identifier | None) -> _Scopes:
    scopes, lines = _Scopes(initial), Lines(text)
    for statement in _statements(text):
        code = statement.code
        assignment = _ASSIGNMENT.fullmatch(code) if statement.closed else None
        if assignment:
            schema = _schema(assignment["schema"])
            if schema is not None and on_schema is not None:
                on_schema()
        elif _SCHEMA_ELEMENTS.match(code):
            schema = scopes.current
        elif _UNAFFECTED.match(code) or not _CHANGES.search(code):
            continue
        else:
            schema = None
        first = lines.at(statement.start)
        scopes.add(first, lines.at(statement.end), schema)
    return scopes


def read_default_schema(value: object) -> Identifier:
    """Read a stated schema like an unquoted name. Raise ``ValueError`` unless it is one simple identifier."""
    name = _schema(value) if isinstance(value, str) and _SIMPLE_NAME.fullmatch(value) else None
    if name is None:
        raise ValueError("default schema must be a single simple PostgreSQL identifier")
    return name


def _schema(value: str) -> Identifier | None:
    if value.casefold() in _NOT_SCHEMAS:
        return None
    if value[0] == "'":
        value = f'"{value[1:-1]}"'  # PostgreSQL reads the string as one quoted name.
    name = _identifier(value)
    return None if name is None or name.key == "$user" else name


def _identifier(value: str) -> Identifier | None:
    return read_identifier(Token("quoted" if value[0] == '"' else "word", value, 0, len(value)))


def _statements(text: str) -> Iterator[_Statement]:
    """Split PostgreSQL text at semicolons and psql commands outside comments, strings and COPY data."""
    parts: list[str] = []
    start, cursor, position = -1, 0, 0
    while match := _LEXEME.search(text, position):
        position = match.end()
        if match["tag"] is not None:
            closing = text.find(match[0], position)
            position = closing + len(match[0]) if closing >= 0 else len(text)
            continue
        if not (match["comment"] or match["meta"] or match["stop"]):
            continue
        piece = text[cursor : match.start()]
        if start < 0 and piece.strip():
            start = match.start() - len(piece.lstrip())
        parts.append(piece)
        if match["comment"]:
            if match[0] == "/*":
                position = _comment_end(text, position)
                if position < 0:
                    yield _Statement(match.start(), len(text), "/*", False)
                    return
            cursor = position
            continue
        code = " ".join(parts).strip()
        if code:
            yield _Statement(start, match.start(), code, match["stop"] is not None)
        if match["meta"]:
            code = match["meta"]
            yield _Statement(match.start(), position, code, False)
        if _COPY_INPUT.match(code):
            end = _COPY_END.search(text, position)
            position = end.end() if end else len(text)
        parts, start, cursor = [], -1, position
    piece = text[cursor:]
    if start < 0:
        start = len(text) - len(piece.lstrip())
    code = " ".join([*parts, piece]).strip()
    if code:
        yield _Statement(start, len(text), code, False)


def _comment_end(text: str, position: int) -> int:
    """Return the end of a block comment, which PostgreSQL allows to nest, or -1 if it is not closed."""
    depth = 1
    for edge in _COMMENT_EDGE.finditer(text, position):
        depth += 1 if edge[0] == "/*" else -1
        if depth == 0:
            return edge.end()
    return -1


__all__ = ["FileLabels", "is_uncertain", "qualify_ddl", "read_default_schema"]
