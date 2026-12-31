"""Find static PostgreSQL statements after which a name no longer means the same table or column.

This is a bounded reader, not a SQL parser. Comments, literals, COPY data, psql commands and function bodies
are skipped. In a dollar-quoted PL/pgSQL ``DO`` body, literal statements count in every branch, because
conditions are not evaluated. ``EXECUTE`` counts there if its whole argument is one static literal.
"""

from __future__ import annotations

import re
from collections.abc import Iterator

from .sql_tokens import (
    MAX_STATEMENT_TOKENS,
    PLPGSQL_TOKEN,
    Lines,
    Token,
    is_symbol,
    read_identifier,
    read_name,
    skip_words,
    word_at,
)

_RELEVANT = re.compile(r"\b(?:DROP|RENAME|SCHEMA)\b", re.IGNORECASE)
_COMMENT_EDGE = re.compile(r"/\*|\*/")
_COPY_COMMAND = re.compile(r"\\copy\b.*\bfrom\s+stdin\b", re.IGNORECASE)
_COPY_END = re.compile(r"^\\\.", re.MULTILINE)
# The tokens that a PL/pgSQL statement may follow, besides a semicolon; ">" ends a <<label>>.
_BEFORE_STATEMENT = frozenset(("BEGIN", "THEN", "ELSE", "LOOP", ">"))
_BEHAVIOR = frozenset(("CASCADE", "RESTRICT"))
_EVERY_TABLE = "*"

_Change = tuple[int, str, str | None]


def invalidations(text: str) -> Iterator[tuple[int, str, str | None]]:
    """Yield the first line of the statement, the unqualified table key and the column key.

    The column is None if the whole table is dropped, renamed or moved to another schema. Keys have the form
    of ``Identifier.key``. A renamed table is reported under its old and its new name, a renamed column under
    its old name only. The table key ``*`` means that a schema was dropped or renamed, so every table is uncertain.
    """
    if not _RELEVANT.search(text):
        return
    lines = Lines(text)
    for statement in _statements(text, 0, len(text)):
        if word_at(statement, 0) != "DO":
            yield from _read(statement, lines)
        elif body := _do_body(statement):
            for part in _statements(text, *body):
                command = _after_control_words(part)
                if word_at(command, 0) == "EXECUTE":
                    yield from _read_execute(text, command, lines)
                else:
                    yield from _read(command, lines)


def _statements(text: str, position: int, stop: int) -> Iterator[list[Token]]:
    """Split the text at semicolons and psql commands; tokens beyond the limit of a statement are left out."""
    tokens: list[Token] = []
    while position < stop and (match := PLPGSQL_TOKEN.match(text, position, stop)):
        kind, value, position = match.lastgroup or "other", match[0], match.end()
        if kind == "skip":
            if value.startswith("/*"):
                position = _comment_end(text, match.start(), stop)
        elif value in (";", "\\"):
            yield tokens
            copies = _reads_copy_data(tokens)
            tokens = []
            if value == "\\":
                newline = text.find("\n", position, stop)
                position = newline if newline >= 0 else stop
                copies = _COPY_COMMAND.match(text, match.start(), position) is not None
            if copies:
                end = _COPY_END.search(text, position, stop)
                position = end.end() if end else stop
        elif len(tokens) < MAX_STATEMENT_TOKENS:
            tokens.append(Token(kind, value, match.start(), match.end()))
    yield tokens


def _comment_end(text: str, start: int, stop: int) -> int:
    """PostgreSQL nests comments, but the tokenizer ends them at the first terminator."""
    depth = 0
    for edge in _COMMENT_EDGE.finditer(text, start, stop):
        depth += 1 if edge[0] == "/*" else -1
        if depth == 0:
            return edge.end()
    return stop


def _reads_copy_data(tokens: list[Token]) -> bool:
    return word_at(tokens, 0) == "COPY" and any(
        word_at(tokens, index) == "FROM" and word_at(tokens, index + 1) == "STDIN" for index in range(len(tokens))
    )


def _do_body(tokens: list[Token]) -> tuple[int, int] | None:
    """Return the offsets inside the dollar quotes of a PL/pgSQL DO statement."""
    body = None
    for index, token in enumerate(tokens):
        if token.kind == "string" and token.text.startswith("$"):
            body = _inside_dollars(token)
            if body is None:
                return None
        elif word_at(tokens, index) == "LANGUAGE":
            language = tokens[index + 1].text if index + 1 < len(tokens) else ""
            if language.strip("'\"").lower() != "plpgsql":
                return None
    return body


def _inside_dollars(token: Token) -> tuple[int, int] | None:
    size = token.text.index("$", 1) + 1
    closed = len(token.text) >= 2 * size and token.text.endswith(token.text[:size])
    return (token.start + size, token.end - size) if closed else None


def _is_change(tokens: list[Token], index: int = 0) -> bool:
    return word_at(tokens, index) in ("ALTER", "DROP") and word_at(tokens, index + 1) in ("TABLE", "SCHEMA")


def _after_control_words(tokens: list[Token]) -> list[Token]:
    """Return the relevant statement that ends ``tokens``, for example the one after ``IF ... THEN``."""
    for index in range(len(tokens)):
        if _is_change(tokens, index) or word_at(tokens, index) == "EXECUTE":
            if index == 0 or tokens[index - 1].text.upper() in _BEFORE_STATEMENT:
                return tokens[index:]
    return []


def _read_execute(text: str, tokens: list[Token], lines: Lines) -> Iterator[_Change]:
    """Read the statements in the literal of an EXECUTE statement; any other argument is dynamic."""
    if len(tokens) != 2 or tokens[1].kind != "string":
        return
    literal = tokens[1]
    if literal.text.startswith("$"):
        if span := _inside_dollars(literal):
            for statement in _statements(text, *span):
                yield from _read(statement, lines)
    # A backslash depends on standard_conforming_strings, and an odd number of quotes is not closed.
    elif literal.text.startswith("'") and "\\" not in literal.text and literal.text.count("'") % 2 == 0:
        decoded = literal.text[1:-1].replace("''", "'")
        decoded_lines = Lines(decoded, lines.at(literal.start))  # Every line break is kept.
        for statement in _statements(decoded, 0, len(decoded)):
            yield from _read(statement, decoded_lines)


def _read(tokens: list[Token], lines: Lines) -> Iterator[_Change]:
    if not _is_change(tokens):
        return
    line = lines.at(tokens[0].start)
    drops = word_at(tokens, 0) == "DROP"
    if word_at(tokens, 1) == "SCHEMA":
        # The name does not matter, so an unclear one counts too. It may itself be "rename".
        if drops or any(word_at(tokens, index) == "RENAME" for index in range(3, len(tokens))):
            yield line, _EVERY_TABLE, None
        return
    index = skip_words(tokens, 2, "IF", "EXISTS")
    if drops:
        for table in _dropped_tables(tokens, index):
            yield line, table, None
        return
    name, index = read_name(tokens, skip_words(tokens, index, "ONLY"))
    if not name:
        return
    for action in _actions(tokens, index + is_symbol(tokens, index, "*")):
        if _ends_table(action):
            yield line, name[-1].key, None
            if new_name := _new_table_name(action):
                yield line, new_name, None
        elif column := _ended_column(action):
            yield line, name[-1].key, column


def _dropped_tables(tokens: list[Token], index: int) -> list[str]:
    """Return the names of a complete list; anything unexpected in it rejects the statement."""
    tables = []
    while True:
        name, index = read_name(tokens, index)
        if not name:
            return []
        tables.append(name[-1].key)
        if not is_symbol(tokens, index, ","):
            return tables if _is_end(tokens, index) else []
        index += 1


def _is_end(tokens: list[Token], index: int) -> bool:
    return index + (word_at(tokens, index) in _BEHAVIOR) == len(tokens)


def _actions(tokens: list[Token], index: int) -> list[list[Token]]:
    """Split the actions of ALTER TABLE at the commas outside parentheses."""
    actions: list[list[Token]] = [[]]
    depth = 0
    for position in range(index, len(tokens)):
        depth += is_symbol(tokens, position, "(") - is_symbol(tokens, position, ")")
        if depth == 0 and is_symbol(tokens, position, ","):
            actions.append([])
        else:
            actions[-1].append(tokens[position])
    return actions


def _ends_table(action: list[Token]) -> bool:
    return (word_at(action, 0), word_at(action, 1)) in (("RENAME", "TO"), ("SET", "SCHEMA"))


def _new_table_name(action: list[Token]) -> str | None:
    """Return the target of RENAME TO. SET SCHEMA keeps the unqualified name, so its target is covered."""
    if word_at(action, 0) != "RENAME" or len(action) != 3:
        return None
    target = read_identifier(action[2])
    return target.key if target else None


def _ended_column(action: list[Token]) -> str | None:
    verb = word_at(action, 0)
    # CONSTRAINT is reserved, so a column of that name is quoted.
    if verb not in ("DROP", "RENAME") or word_at(action, 1) == "CONSTRAINT":
        return None
    index = skip_words(action, 1, "COLUMN")
    if verb == "DROP":
        index = skip_words(action, index, "IF", "EXISTS")
    column = read_identifier(action[index]) if index < len(action) else None
    complete = _is_end(action, index + 1) if verb == "DROP" else word_at(action, index + 1) == "TO"
    return column.key if column and complete else None


__all__ = ["invalidations"]
