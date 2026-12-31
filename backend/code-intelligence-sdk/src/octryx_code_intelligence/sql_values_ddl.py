"""Read the columns that a PL/pgSQL ``DO`` block adds from literal ``VALUES`` rows, without running it.

Exactly one loop shape is recognized: ``FOR rec IN SELECT * FROM (VALUES ...) AS alias (...) LOOP`` whose only
statement adds the column of the row with ``EXECUTE format('ALTER TABLE %I.%I ADD COLUMN %I %s %s', ...)`` if
``information_schema.columns`` does not list it yet. Schema and table must be text variables that the outer
DECLARE section initializes with a literal and that nothing in the block can write to.

Every row value is a literal or NULL, and the type and option fragments must match a short allowlist. Any
deviation skips the whole loop. As in ``sql_do_blocks``, surrounding conditions are not evaluated.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from typing import NamedTuple

from .sql_column_types import COLUMN_OPTIONS, COLUMN_TYPE
from .sql_ddl import Column, Relation
from .sql_do_blocks import read_do_block
from .sql_tokens import (
    MAX_STATEMENT_TOKENS,
    PLPGSQL_TOKEN,
    Identifier,
    Lines,
    Token,
    dialect_patterns,
    read_identifier,
    word_at,
)

MAX_ADDED_COLUMNS = 1600  # A PostgreSQL table cannot have more columns.
_MAX_NAME_BYTES = 63  # PostgreSQL truncates longer names.

_TEXT_TYPES = frozenset(("TEXT", "VARCHAR", "NAME"))
_STATEMENT_STARTS = frozenset((";", "BEGIN", "THEN", "ELSE", "LOOP"))

_FLAGS = re.IGNORECASE | re.ASCII
_FORMAT = re.compile(r"\s*ALTER\s+TABLE\s+%I\.%I\s+ADD\s+COLUMN\s+%I\s+%s\s+%s\s*;?\s*", _FLAGS)


class _Row(NamedTuple):
    values: list[str | None]
    start: int
    end: int


class _OtherShapeError(ValueError):
    """The tokens are not the one statement that this module recognizes."""


def values_alters(text: str, *, on_limit=None) -> Iterator[Relation]:
    """Yield one ``alter`` relation per recognized loop, with a column on the lines of each row."""
    scan, _ = dialect_patterns(text)
    lines, position = Lines(text), 0
    while match := scan.search(text, position):
        position = match.end()
        block = read_do_block(text, position) if match.lastgroup == "do" else None
        if block is None:
            continue  # The scan goes on after DO and skips the quoted body.
        tokens = _body_tokens(text, position, block.end, on_limit)
        position = block.end
        constants = _constants(tokens)
        for index in range(1, len(tokens)):
            if word_at(tokens, index) == "FOR" and _starts_statement(tokens, index):
                try:
                    yield _read_loop(_Reader(tokens, index), constants, lines, on_limit)
                except _OtherShapeError:
                    continue


def _body_tokens(text: str, start: int, end: int, on_limit=None) -> list[Token]:
    """Tokenize the dollar-quoted body of a block that ``read_do_block`` accepted; empty if it is too long."""
    literals = (match for match in PLPGSQL_TOKEN.finditer(text, start, end) if match.lastgroup == "string")
    body = next(match for match in literals if match[0].startswith("$"))  # An accepted block has one.
    size = body[0].index("$", 1) + 1
    tokens: list[Token] = []
    for part in PLPGSQL_TOKEN.finditer(text, body.start() + size, body.end() - size):
        kind = part.lastgroup or "other"
        if kind == "skip":
            continue
        if len(tokens) >= MAX_STATEMENT_TOKENS:
            if on_limit:
                on_limit()
            return []
        tokens.append(Token(kind, part[0], part.start(), part.end()))
    return tokens


def _starts_statement(tokens: list[Token], index: int) -> bool:
    after_label = index > 1 and tokens[index - 1].text == tokens[index - 2].text == ">"
    return after_label or tokens[index - 1].text.upper() in _STATEMENT_STARTS


def _variable(token: Token) -> str | None:
    """Return the exact name that PL/pgSQL gives a variable or field."""
    if token.kind == "word":
        return token.text.lower()
    if token.kind == "quoted" and token.text[0] == '"':
        return token.text[1:-1].replace('""', '"')
    return None


class _Reader:
    """Consume the expected tokens in order or raise ``_OtherShapeError``."""

    def __init__(self, tokens: list[Token], index: int) -> None:
        self._tokens, self._index = tokens, index

    def take(self) -> Token:
        if self._index >= len(self._tokens):
            raise _OtherShapeError
        self._index += 1
        return self._tokens[self._index - 1]

    def accept(self, *expected: str) -> bool:
        """Consume the tokens if all of them follow. Quoted text keeps its quotes, so it never matches."""
        following = self._tokens[self._index : self._index + len(expected)]
        if [token.text.upper() for token in following] != list(expected):
            return False
        self._index += len(expected)
        return True

    def expect(self, expected: str) -> None:
        if not self.accept(*expected.split()):
            raise _OtherShapeError

    def name(self) -> str:
        name = _variable(self.take())
        if name is None:
            raise _OtherShapeError
        return name

    def field(self, record: str) -> str:
        if self.name() != record:
            raise _OtherShapeError
        self.expect(".")
        return self.name()

    def literal(self) -> str:
        """Read an ordinary string literal; a backslash depends on standard_conforming_strings."""
        token = self.take()
        if token.kind != "string" or token.text[0] != "'" or "\\" in token.text:
            raise _OtherShapeError
        return token.text[1:-1].replace("''", "'")

    def row(self) -> _Row:
        first = self._index
        self.expect("(")
        values = [None if self.accept("NULL") else self.literal()]
        while self.accept(","):
            values.append(None if self.accept("NULL") else self.literal())
        self.expect(")")
        return _Row(values, self._tokens[first].start, self._tokens[self._index - 1].end)


def _constants(tokens: list[Token]) -> dict[str, str]:
    """Return the text variables of the outer DECLARE section that keep their literal value."""
    index = 5 if tokens and tokens[0].text == "<" else 0  # A <<label>> has five tokens.
    values: dict[str, str] = {}
    declared: set[str | None] = set()
    unusable: set[str | None] = set()
    while index < len(tokens) and word_at(tokens, index) != "BEGIN":
        if word_at(tokens, index) == "DECLARE":
            index += 1
            continue
        name = _variable(tokens[index])
        if name in declared:
            unusable.add(name)
        declared.add(name)
        try:
            if name is not None:
                values[name] = _initial_text(_Reader(tokens, index + 1))
        except _OtherShapeError:
            unusable.add(name)
        index = next((at for at in range(index, len(tokens)) if tokens[at].text == ";"), len(tokens)) + 1
    unusable |= _written(tokens, index)
    return {name: value for name, value in values.items() if name not in unusable}


def _initial_text(reader: _Reader) -> str:
    reader.accept("CONSTANT")
    if reader.take().text.upper() not in _TEXT_TYPES:
        raise _OtherShapeError
    reader.accept("NOT", "NULL")
    if not (reader.accept(":", "=") or reader.accept("=") or reader.accept("DEFAULT")):
        raise _OtherShapeError
    value = reader.literal()
    reader.expect(";")
    return value


def _written(tokens: list[Token], begin: int) -> set[str | None]:
    """Return every name that the block may assign, alias or shadow, erring on the side of too many."""
    written: set[str | None] = set()  # Includes the catalog columns, which are ambiguous as variables.
    # While set, all names count, up to this word or, except in a nested DECLARE section, a semicolon.
    until = ""
    for index, token in enumerate(tokens):
        word = word_at(tokens, index)
        if until and (word == until or (token.text == ";" and until != "BEGIN")):
            until = ""
        elif word == "DECLARE" and index > begin:
            until = "BEGIN"
        elif until == "BEGIN":
            written.add(_variable(token))
        elif word == "CALL" or (word == "INTO" and word_at(tokens, index - 1) not in ("INSERT", "MERGE")):
            until = ";"
        elif word in ("FOR", "FOREACH") and not until:
            until = "IN"  # Loop targets; also covers ALIAS FOR.
        elif until:
            written.add(_variable(token))
        else:
            following = [part.text for part in tokens[index + 1 : index + 3]]
            if following[:1] == ["="] or following == [":", "="]:
                written.add(_variable(token))
    return written


def _read_loop(reader: _Reader, constants: dict[str, str], lines: Lines, on_limit=None) -> Relation:
    first = reader.take()
    record = reader.name()
    reader.expect("IN SELECT * FROM ( VALUES")
    rows = [reader.row()]
    while reader.accept(","):
        if len(rows) >= MAX_ADDED_COLUMNS:
            if on_limit:
                on_limit()
            raise _OtherShapeError
        rows.append(reader.row())
    reader.expect(")")
    reader.accept("AS")
    reader.name()
    reader.expect("(")
    fields = [reader.name()]
    while reader.accept(","):
        fields.append(reader.name())
    reader.expect(") LOOP IF NOT EXISTS ( SELECT 1 FROM INFORMATION_SCHEMA . COLUMNS WHERE TABLE_SCHEMA =")
    schema = reader.name()
    reader.expect("AND TABLE_NAME =")
    table = reader.name()
    reader.expect("AND COLUMN_NAME =")
    column = reader.field(record)
    reader.expect(") THEN EXECUTE FORMAT (")
    if not _FORMAT.fullmatch(reader.literal()):
        raise _OtherShapeError
    for expected in (schema, table):
        reader.expect(",")
        if reader.name() != expected:
            raise _OtherShapeError
    used = []
    for _ in range(3):
        reader.expect(",")
        used.append(reader.field(record))
    reader.expect(") ; END IF ; END LOOP")
    last = reader.take()
    if last.text != ";":  # The label of the loop.
        last = reader.take()
    if last.text != ";" or used[0] != column or not {schema, table} <= constants.keys():
        raise _OtherShapeError
    if len(set(fields)) != len(fields) or not set(used) <= set(fields):
        raise _OtherShapeError
    name = (_identifier(constants[schema]), _identifier(constants[table]))
    columns = _columns(rows, fields, used, lines)
    return Relation("alter", name, lines.at(first.start), lines.at(last.end), columns)


def _columns(rows: list[_Row], fields: list[str], used: list[str], lines: Lines) -> list[Column]:
    name_at, type_at, options_at = (fields.index(field) for field in used)
    columns: dict[str, Column] = {}
    for row in rows:
        if len(row.values) != len(fields):
            raise _OtherShapeError
        name, kind, options = row.values[name_at], row.values[type_at], row.values[options_at]
        # format() renders NULL as an empty string, which is only valid for the options.
        if name is None or not COLUMN_TYPE.fullmatch(kind or "") or not COLUMN_OPTIONS.fullmatch(options or ""):
            raise _OtherShapeError
        # The condition of the loop skips a name that an earlier row has added.
        if name not in columns:
            columns[name] = Column(_identifier(name), lines.at(row.start), lines.at(row.end))
    return list(columns.values())


def _identifier(value: str) -> Identifier:
    """Read ``value`` as ``%I`` writes it: a quoted name that keeps its exact spelling."""
    quoted = '"' + value.replace('"', '""') + '"'
    name = read_identifier(Token("quoted", quoted, 0, len(quoted)))
    if name is None or len(value.encode("utf-8", "replace")) > _MAX_NAME_BYTES:
        raise _OtherShapeError
    return name


__all__ = ["MAX_ADDED_COLUMNS", "values_alters"]
