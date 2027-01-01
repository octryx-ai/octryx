"""Read the columns that a T-SQL cursor adds from literal ``VALUES`` rows, without running it.

Only literal VALUES and a verified sp_executesql template are supported.
Conditions around the whole shape are not evaluated.
"""

from __future__ import annotations

import re
from collections.abc import Iterator

from .sql_cursor_tokens import (
    STATEMENT_STARTS,
    OtherShapeError,
    Reader,
    cursor_uses,
    is_column_definition,
    read_batches,
    require,
    written_variables,
)
from .sql_cursor_types import Loop, Variable
from .sql_ddl import Column, Relation
from .sql_tokens import MAX_IDENTIFIER_CHARS, Identifier, Lines, Token, word_at

MAX_CURSOR_ROWS = 1024  # A SQL Server table cannot have more ordinary columns.
_MAX_STATEMENT_CHARS = 4000  # Concatenation cuts longer text unless an operand has the size MAX.

_CURSOR = re.compile(r"\bCURSOR\b", re.IGNORECASE)
_CURSOR_OPTIONS = ("LOCAL", "GLOBAL", "FORWARD_ONLY", "STATIC", "FAST_FORWARD", "READ_ONLY")
_MODULES = frozenset(("PROC", "PROCEDURE", "FUNCTION", "TRIGGER"))
_UNSUPPORTED = frozenset(("GOTO", "NOEXEC", "PARSEONLY", "FMTONLY"))
_TEMPLATE = tuple(re.compile(part, re.I | re.A) for part in (r"\s*ALTER\s+TABLE\s*", r"\s*\.\s*", r"\s*ADD\s*"))


def cursor_alters(text: str, *, on_limit=None) -> Iterator[Relation]:
    """Yield one ``alter`` relation per recognized cursor, with a column on the lines of each row."""
    if not _CURSOR.search(text):
        return
    lines = Lines(text)
    for tokens in read_batches(text, on_limit):
        declared = [at for at in range(len(tokens)) if word_at(tokens, at) == "DECLARE"]
        cursors = [at for at in declared if word_at(tokens, at + 2) == "CURSOR"]
        if not cursors or _is_inert(tokens):
            continue
        batch = _Batch(tokens)
        for index in cursors:
            try:
                relation = _read_cursor(batch, index, lines, on_limit)
            except OtherShapeError:
                continue
            yield relation


def _is_inert(tokens: list[Token]) -> bool:
    """Skip modules, which only run when called, and batches whose order of execution is unclear."""
    module = word_at(tokens, 0) in ("CREATE", "ALTER") and any(word_at(tokens, at) in _MODULES for at in (1, 2, 3))
    return module or any(word_at(tokens, at) in _UNSUPPORTED for at in range(len(tokens)))


class _Batch:
    """The variables, cursor statements and BEGIN blocks of one batch."""

    def __init__(self, tokens: list[Token]) -> None:
        self.tokens = tokens
        self._variables = _variables(tokens)
        self._written = written_variables(tokens)
        self._cursor_uses = cursor_uses(tokens)
        self._blocks: list[int] = []  # The innermost block of each token.
        self._parents = [-1]
        self._conditional: list[bool] = []  # Whether IF, ELSE or WHILE controls a statement that starts here.
        self._exits: dict[int, int] = {}  # The first unconditional exit of a block.
        self._read_blocks()

    def _read_blocks(self) -> None:
        block, depth, conditional = 0, 0, False
        outer: list[int] = []  # Blocks to return to at END; -1 for a CASE expression.
        for index, token in enumerate(self.tokens):
            self._blocks.append(block)
            self._conditional.append(conditional)
            word, following = word_at(self.tokens, index), word_at(self.tokens, index + 1)
            if token.text == ";":
                conditional, depth = False, 0
            elif token.text in ("(", ")"):
                depth = max(0, depth + (1 if token.text == "(" else -1))
            elif word == "CASE":
                outer.append(-1)
            elif word == "BEGIN" and following not in ("TRAN", "TRANSACTION", "DISTRIBUTED"):
                outer.append(block)
                self._parents.append(block)
                block, conditional = len(self._parents) - 1, False
            elif word == "END":
                if outer and (parent := outer.pop()) >= 0:
                    block, conditional = parent, False
            elif depth or (outer and outer[-1] < 0):
                continue
            elif word in ("IF", "ELSE", "WHILE"):
                # DROP TABLE IF EXISTS name is no condition, unlike IF EXISTS (...).
                conditional = following != "EXISTS" or [part.text for part in self.tokens[index + 2 : index + 3]] == [
                    "("
                ]
            elif word in STATEMENT_STARTS:
                if word in ("RETURN", "THROW") and not conditional:
                    self._exits.setdefault(block, index)
                conditional = False  # A condition controls one statement only.

    def _enclosing(self, index: int) -> Iterator[int]:
        block = self._blocks[index]
        while block >= 0:
            yield block
            block = self._parents[block]

    def _runs_before(self, first: int, index: int) -> bool:
        """Tell whether the statement at ``first`` always runs before the one at ``index``."""
        return first < index and not self._conditional[first] and self._blocks[first] in self._enclosing(index)

    def opening(self, declared: int, cursor: str) -> int:
        """Return the OPEN statement that is the next use of a declared cursor, in the same block."""
        index = next((use for use in self._cursor_uses.get(cursor, []) if use > declared), len(self.tokens))
        require(word_at(self.tokens, index) == "OPEN" and self._blocks[index] == self._blocks[declared])
        require(self._runs_before(declared, index) and not self._conditional[index])
        require(all(self._exits.get(block, index) >= index for block in self._enclosing(index)))
        return index

    def constant(self, name: str, index: int) -> Identifier:
        variable = self._variables.get(name)
        require(variable and variable.value and name not in self._written and self._runs_before(variable.index, index))
        return _identifier(variable.fit(variable.value))

    def text_variable(self, name: str, index: int) -> Variable:
        variable = self._variables.get(name)
        require(variable and variable.capacity and variable.index < index)
        return variable


def _variables(tokens: list[Token]) -> dict[str, Variable]:
    """Return the scalar variables; a list is read up to its first initial value that is not a single token."""
    found: dict[str, Variable] = {}
    repeated: set[str] = set()
    for index in range(len(tokens)):
        if word_at(tokens, index) != "DECLARE":
            continue
        reader, more = Reader(tokens, index + 1), True
        try:
            while more:
                name = reader.variable()
                if name in found:
                    repeated.add(name)
                reader.accept("AS")
                kind, size = reader.take("word").text.upper(), 1
                if reader.accept("("):
                    size = 2**30 if reader.accept("MAX") else reader.number()
                    if reader.accept(","):
                        reader.number()
                    reader.expect(")")
                value = reader.take() if reader.accept("=") else None
                more = reader.accept(",")
                require(more or reader.at_end())
                capacity = {"NVARCHAR": size, "VARCHAR": size, "SYSNAME": MAX_IDENTIFIER_CHARS}.get(kind, 0)
                found[name] = Variable(kind, capacity, value, index)
        except OtherShapeError:
            continue
    return {name: variable for name, variable in found.items() if name not in repeated}


def _read_cursor(batch: _Batch, index: int, lines: Lines, on_limit=None) -> Relation:
    reader = Reader(batch.tokens, index + 1)
    cursor = reader.name()
    reader.expect("CURSOR")
    while any(reader.accept(option) for option in _CURSOR_OPTIONS):
        pass
    reader.expect("FOR SELECT")
    selected = [] if reader.accept("*") else reader.names()
    reader.expect("FROM ( VALUES")
    rows = [reader.row()]
    while reader.accept(","):
        row = reader.row()
        if len(rows) <= MAX_CURSOR_ROWS:
            rows.append(row)
    reader.expect(")")
    reader.accept("AS")
    reader.name()
    reader.expect("(")
    fields = reader.names()
    reader.expect(")")
    selected = selected or fields
    require(reader.at_end() and len(set(fields)) == len(fields) and set(selected) <= set(fields))
    opened = batch.opening(index, cursor)
    loop = _read_loop(Reader(batch.tokens, opened), cursor)
    require(len(loop.fetched) == len(selected) and len({*loop.fetched, loop.sql}) == len(selected) + 1)
    require(len(set(loop.used)) == 3 and set(loop.used) <= set(loop.fetched))
    variables = {name: batch.text_variable(name, opened) for name in (*loop.fetched, loop.sql)}
    require(variables[loop.sql].kind == "NVARCHAR")
    name = batch.constant(loop.schema, opened), batch.constant(loop.table, opened)
    if len(rows) > MAX_CURSOR_ROWS:
        if on_limit:
            on_limit()
        raise OtherShapeError
    sources = [(fields.index(selected[loop.fetched.index(used)]), variables[used]) for used in loop.used]
    limit = min(variables[loop.sql].capacity, _MAX_STATEMENT_CHARS)
    limit -= sum(map(len, loop.literals)) + sum(_quoted_size(part.text) for part in name)
    columns: dict[str, Column] = {}
    for row, start, end in rows:
        require(len(row) == len(fields))
        values = [(variable, row[at]) for at, variable in sources]
        if any(literal is None for _, literal in values):
            continue  # NULL makes the whole statement NULL, which adds nothing.
        text, kind, options = (variable.fit(literal) for variable, literal in values)
        column = _identifier(text)
        definition = loop.literals[3] + kind + loop.literals[4] + options + loop.literals[5]
        require(_quoted_size(text) + len(kind) + len(options) <= limit and is_column_definition(definition))
        # The condition of the loop skips a name that an earlier row has added.
        if column.key not in columns:
            columns[column.key] = Column(column, lines.at(start), lines.at(end))
    require(columns)
    return Relation("alter", name, lines.at(batch.tokens[index].start), lines.at(loop.end), list(columns.values()))


def _read_loop(reader: Reader, cursor: str) -> Loop:
    reader.expect("OPEN")
    require(reader.name() == cursor)
    reader.expect(";")
    fetched = _fetch(reader, cursor)
    reader.expect("WHILE @@FETCH_STATUS = 0 BEGIN IF NOT EXISTS ( SELECT")
    require(reader.accept("1") or reader.accept("*"))
    reader.expect("FROM INFORMATION_SCHEMA . COLUMNS WHERE TABLE_SCHEMA =")
    schema = reader.variable()
    reader.expect("AND TABLE_NAME =")
    table = reader.variable()
    reader.expect("AND COLUMN_NAME =")
    column = reader.variable()
    reader.expect(") BEGIN SET")
    sql = reader.variable()
    reader.expect("=")
    literals = [reader.text()]
    for expected in (schema, table, column):
        reader.expect("+ QUOTENAME (")
        require(reader.variable() == expected)
        reader.expect(") +")
        literals.append(reader.text())
    require(all(pattern.fullmatch(part) for pattern, part in zip(_TEMPLATE, literals[:3], strict=True)))
    reader.expect("+")
    kind = reader.variable()
    reader.expect("+")
    literals.append(reader.text())
    reader.expect("+")
    options = reader.variable()
    literals.append(reader.text() if reader.accept("+") else "")
    reader.expect(";")
    require(reader.accept("EXEC") or reader.accept("EXECUTE"))
    reader.accept("SYS", ".")
    reader.expect("SP_EXECUTESQL")
    require(reader.variable() == sql)
    reader.expect("; END ;")
    require(_fetch(reader, cursor) == fetched)
    for before in ("END ; CLOSE", "; DEALLOCATE"):
        reader.expect(before)
        require(reader.name() == cursor)
    reader.expect(";")
    return Loop(fetched, schema, table, (column, kind, options), literals, sql, reader.last.end)


def _fetch(reader: Reader, cursor: str) -> list[str]:
    reader.expect("FETCH NEXT FROM")
    require(reader.name() == cursor)
    reader.expect("INTO")
    fetched: list[str] = []
    while not fetched or reader.accept(","):
        fetched.append(reader.variable())
    reader.expect(";")
    return fetched


def _identifier(value: str) -> Identifier:
    """Read ``value`` as QUOTENAME writes it: a bracketed name, which ignores case like other bracketed names."""
    require(value and value == value.strip() and value.isprintable() and len(value) <= MAX_IDENTIFIER_CHARS)
    return Identifier(value, value.casefold())


def _quoted_size(value: str) -> int:
    return len(value) + value.count("]") + 2


__all__ = ["MAX_CURSOR_ROWS", "cursor_alters"]
