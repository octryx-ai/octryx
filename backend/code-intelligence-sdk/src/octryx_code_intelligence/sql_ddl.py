"""Read table, view, column, index and foreign key declarations from SQL text.

This is a bounded DDL reader, not a SQL parser. Comments, string literals, COPY data and
dollar-quoted bodies are skipped, except for the literal table, materialized view and
index statements of PL/pgSQL DO blocks (see ``sql_do_blocks``) and the table and index statements that
such a block executes from one static literal (see ``sql_execute``). Other literals and default values
never reach the result.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass, field

from .sql_defaults import default_target
from .sql_do_blocks import read_do_block
from .sql_execute import read_execute
from .sql_like import read_like_sources
from .sql_tokens import (
    MAX_IDENTIFIER_CHARS,
    MAX_NAME_PARTS,
    MAX_STATEMENT_TOKENS,
    PLPGSQL_TOKEN,
    Identifier,
    Lines,
    Name,
    Token,
    column_names,
    dialect_patterns,
    is_symbol,
    read_group,
    read_identifier,
    read_name,
    read_statement,
    skip_words,
    word_at,
)

_MODIFIERS = frozenset(
    "OR REPLACE GLOBAL LOCAL TEMPORARY TEMP UNLOGGED EXTERNAL FOREIGN FORCE EDITIONABLE MATERIALIZED RECURSIVE "
    "UNIQUE CLUSTERED NONCLUSTERED FULLTEXT SPATIAL BITMAP TRANSIENT".split()
)
_INDEX_WORDS = frozenset(("KEY", "INDEX"))
_INDEX_KINDS = frozenset(("UNIQUE", "FULLTEXT", "SPATIAL"))
_CONSTRAINTS = frozenset("CONSTRAINT PRIMARY FOREIGN UNIQUE CHECK EXCLUDE LIKE FULLTEXT SPATIAL".split())
_NOT_ADDED_COLUMNS = frozenset("DEFAULT PARTITION SUBPARTITION PERIOD SYSTEM".split())


@dataclass(frozen=True, slots=True)
class Column:
    name: Identifier
    start: int
    end: int


@dataclass(frozen=True, slots=True)
class ForeignKey:
    columns: Name
    target: Name
    target_columns: Name
    line: int


@dataclass(frozen=True, slots=True)
class Index:
    name: Name
    table: Name
    columns: Name
    start: int
    end: int


@dataclass(slots=True)
class Relation:
    """A created table or view, or the additions of one ALTER TABLE statement."""

    kind: str
    name: Name
    start: int
    end: int
    columns: list[Column] = field(default_factory=list)
    foreign_keys: list[ForeignKey] = field(default_factory=list)
    indexes: list[Index] = field(default_factory=list)
    # The tables of PostgreSQL LIKE clauses as written; their columns are not copied here.
    like_sources: tuple[Name, ...] = ()
    in_block: bool = False
    defaults: Name = ()


def read_ddl(
    text: str, *, sqlserver: bool = False, on_limit: Callable[[], None] | None = None
) -> Iterator[Relation | Index]:
    """Yield the declarations; ``on_limit`` reports a cut statement or an unreadable PL/pgSQL DO block."""
    scan, token = dialect_patterns(text)
    lines = Lines(text)
    position = 0
    while match := scan.search(text, position):
        position = match.end()
        if match.lastgroup == "do":
            block = read_do_block(text, position, on_unreadable=on_limit)
            if block is None:
                continue  # The scan goes on after DO and skips the quoted body.
            position = block.end
            for statement in block.statements:
                if statement.kind == "string":
                    if item := _executed(statement, lines, on_limit):
                        if isinstance(item, Relation) and item.kind == "table":
                            item.in_block = True
                        yield item
                    continue
                tokens, _ = read_statement(PLPGSQL_TOKEN, text, statement.start, on_limit=on_limit)
                item = _declaration(tokens, lines)
                plain_view = isinstance(item, Relation) and item.kind == "view" and word_at(tokens, 1) != "MATERIALIZED"
                if item and not plain_view:
                    if isinstance(item, Relation) and item.kind == "table":
                        item.in_block = True
                    yield item
        elif match.lastgroup == "ddl":
            tokens, position = read_statement(token, text, match.start(), on_limit=on_limit)
            if item := _declaration(tokens, lines, sqlserver):
                if isinstance(item, Relation) and "do" not in scan.groupindex:
                    item.like_sources = ()  # A file in a backslash dialect is not PostgreSQL.
                yield item


def _executed(literal: Token, lines: Lines, on_limit: Callable[[], None] | None) -> Relation | Index | None:
    """Read the table or index statement in the literal of an EXECUTE statement."""
    statement = read_execute(literal)
    if statement is None:
        return None
    tokens, _ = read_statement(PLPGSQL_TOKEN, statement, 0, on_limit=on_limit)
    item = _declaration(tokens, Lines(statement, lines.at(literal.start)))
    return None if isinstance(item, Relation) and item.kind == "view" else item


def _declaration(tokens: list[Token], lines: Lines, sqlserver: bool = False) -> Relation | Index | None:
    return _alter(tokens, lines, sqlserver) if word_at(tokens, 0) == "ALTER" else _create(tokens, lines)


def _create(tokens: list[Token], lines: Lines) -> Relation | Index | None:
    index = 1
    while word_at(tokens, index) in _MODIFIERS:
        index += 1
    target = word_at(tokens, index)
    if target == "INDEX":
        return _create_index(tokens, index + 1, lines)
    if target not in ("TABLE", "VIEW"):
        return None
    name, index = read_name(tokens, skip_words(tokens, index + 1, "IF", "NOT", "EXISTS"))
    if not name:
        return None
    start = lines.at(tokens[0].start)
    if target == "VIEW":
        return Relation("view", name, start, lines.at(tokens[-1].end))
    relation = Relation("table", name, start, start)
    end = index
    if is_symbol(tokens, index, "(") and word_at(tokens, index + 1) not in ("SELECT", "WITH"):
        items, end = read_group(tokens, index)
        relation.like_sources = read_like_sources(tokens[:index], items)
        for item in items:
            _definition(relation, item, lines)
    relation.end = lines.at(tokens[end - 1].end)
    return relation


def _create_index(tokens: list[Token], index: int, lines: Lines) -> Index | None:
    index = skip_words(tokens, skip_words(tokens, index, "CONCURRENTLY"), "IF", "NOT", "EXISTS")
    if word_at(tokens, index) == "ON":
        return None  # The database generates the name.
    name, index = read_name(tokens, index)
    if not name or word_at(tokens, index) != "ON":
        return None
    table, index = read_name(tokens, skip_words(tokens, index + 1, "ONLY"))
    if word_at(tokens, index) == "USING":
        index += 2
    if not table or not is_symbol(tokens, index, "("):
        return None
    items, end = read_group(tokens, index)
    columns = column_names(items)
    if word_at(tokens, end) == "INCLUDE" and is_symbol(tokens, end + 1, "("):
        included, end = read_group(tokens, end + 1)
        columns += column_names(included)
    return Index(name, table, columns, lines.at(tokens[0].start), lines.at(tokens[end - 1].end))


def _alter(tokens: list[Token], lines: Lines, sqlserver: bool) -> Relation | None:
    if word_at(tokens, 1) != "TABLE":
        return None
    name, index = read_name(tokens, skip_words(tokens, skip_words(tokens, 2, "IF", "EXISTS"), "ONLY"))
    if not name:
        return None
    relation = Relation("alter", name, lines.at(tokens[0].start), 0)
    depth, action = 0, []
    actions = [action]
    for position in range(index, len(tokens)):
        depth += is_symbol(tokens, position, "(") - is_symbol(tokens, position, ")")
        if depth == 0 and is_symbol(tokens, position, ","):
            action = []
            actions.append(action)
        else:
            action.append(tokens[position])
    adding = False
    for action in actions:
        start = skip_words(action, skip_words(action, 0, "WITH", "CHECK"), "WITH", "NOCHECK")
        verb = word_at(action, start)
        if verb == "ADD":
            start += 1
            adding = sqlserver
        elif not adding or verb in {"DROP", "ALTER", "SWITCH", "CHECK", "NOCHECK", "SET", "REBUILD"}:
            adding = False
            continue
        if sqlserver and (target := default_target(action, start)):
            relation.defaults += (target,)
            continue
        column = skip_words(action, start, "COLUMN")
        explicit = column > start
        body = skip_words(action, column, "IF", "NOT", "EXISTS")
        if is_symbol(action, body, "("):
            for item in read_group(action, body)[0]:
                _definition(relation, item, lines)
        elif explicit or word_at(action, body) not in _NOT_ADDED_COLUMNS:
            _definition(relation, action[body:], lines)
    relation.end = lines.at(tokens[-1].end)
    return relation


def _definition(relation: Relation, item: list[Token], lines: Lines) -> None:
    """Record one column, key or constraint of a table body."""
    if not item:
        return
    first = word_at(item, 0)
    keyword = 1 if first in _INDEX_KINDS and word_at(item, 1) in _INDEX_WORDS else 0
    if word_at(item, keyword) in _INDEX_WORDS and (keyword or _is_inline_index(item)):
        name, index = read_name(item, keyword + 1)
        if word_at(item, index) == "USING":
            index += 2
        if name and is_symbol(item, index, "("):
            columns = column_names(read_group(item, index)[0])
            span = lines.at(item[0].start), lines.at(item[-1].end)
            relation.indexes.append(Index(name, relation.name, columns, *span))
        return
    columns: Name = ()
    if first in _CONSTRAINTS:
        for index in range(len(item)):
            if word_at(item, index) == "FOREIGN" and word_at(item, index + 1) == "KEY":
                index += 2
                if not is_symbol(item, index, "("):
                    index = read_name(item, index)[1]
                if is_symbol(item, index, "("):
                    columns = column_names(read_group(item, index)[0])
                break
        else:
            return
    else:
        name = read_identifier(item[0])
        if name is None:
            return
        columns = (name,)
        relation.columns.append(Column(name, lines.at(item[0].start), lines.at(item[-1].end)))
    for index in range(1, len(item)):
        if word_at(item, index) == "REFERENCES":
            target, after = read_name(item, index + 1)
            target_columns = column_names(read_group(item, after)[0]) if is_symbol(item, after, "(") else ()
            if target:
                line = lines.at(item[index].start)
                relation.foreign_keys.append(ForeignKey(columns, target, target_columns, line))
            return


def _is_inline_index(item: list[Token]) -> bool:
    """Tell ``KEY name (column)`` from a column called key, such as ``key varchar(10)``."""
    if is_symbol(item, 1, "("):
        return True
    if len(item) < 4:
        return False
    if item[1].kind == "quoted":
        return True
    return word_at(item, 2) == "USING" or (is_symbol(item, 2, "(") and item[3].kind in ("word", "quoted"))


__all__ = [
    "MAX_IDENTIFIER_CHARS",
    "MAX_NAME_PARTS",
    "MAX_STATEMENT_TOKENS",
    "Column",
    "ForeignKey",
    "Identifier",
    "Index",
    "Name",
    "Relation",
    "read_ddl",
]


def name_label(name: Name) -> str:
    return ".".join(part.text for part in name)


def name_keys(name: Name) -> tuple[str, ...]:
    return tuple(part.key for part in name)
