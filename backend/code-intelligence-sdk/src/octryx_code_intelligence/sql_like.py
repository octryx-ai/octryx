"""Read the source tables of PostgreSQL ``CREATE TABLE ... (LIKE source [INCLUDING | EXCLUDING option ...])``.

Only the complete PostgreSQL clause counts. One clause that does not follow it rejects all sources of the
statement, because the statement is then not PostgreSQL. Names are returned as written, without a schema guess.
"""

from __future__ import annotations

from .sql_tokens import Name, Token, read_name, word_at

_TABLE_MODIFIERS = frozenset("GLOBAL LOCAL TEMPORARY TEMP UNLOGGED".split())
_OPTIONS = frozenset(
    "ALL COMMENTS COMPRESSION CONSTRAINTS DEFAULTS GENERATED IDENTITY INDEXES STATISTICS STORAGE".split()
)
_MAX_SOURCE_PARTS = 3  # Database, schema and table.


def read_like_sources(header: list[Token], items: list[list[Token]]) -> tuple[Name, ...]:
    """Return the LIKE sources among the body ``items`` in written order.

    ``header`` holds the tokens of the statement before its body, from CREATE to the table name.
    """
    if not _is_postgres_header(header):
        return ()
    sources = []
    for item in items:
        if word_at(item, 0) != "LIKE":
            continue
        source = _source(item)
        if not source:
            return ()
        sources.append(source)
    return tuple(sources)


def _is_postgres_header(header: list[Token]) -> bool:
    index = 1
    while word_at(header, index) in _TABLE_MODIFIERS:
        index += 1
    return word_at(header, index) == "TABLE" and _has_postgres_quotes(header)


def _source(item: list[Token]) -> Name:
    name, index = read_name(item, 1)
    if len(name) > _MAX_SOURCE_PARTS or not _has_postgres_quotes(item[:index]):
        return ()
    while index < len(item):
        if word_at(item, index) not in ("INCLUDING", "EXCLUDING") or word_at(item, index + 1) not in _OPTIONS:
            return ()
        index += 2
    return name


def _has_postgres_quotes(tokens: list[Token]) -> bool:
    """PostgreSQL quotes names with double quotes only, never with backticks or brackets."""
    return all(token.kind != "quoted" or token.text.startswith('"') for token in tokens)


__all__ = ["read_like_sources"]
