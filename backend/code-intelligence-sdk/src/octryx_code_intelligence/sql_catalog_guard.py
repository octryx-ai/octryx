"""Find CREATE TABLE statements that a two-branch catalog check in a PL/pgSQL DO block skips.

Exactly one structure is accepted. The block declares its variables with literal values, looks the table
up in ``information_schema.tables`` with and without its schema as its first statement, and creates the
table in the statement directly after that. Nothing can change a variable between the check and the
CREATE statement. Statements after the guard run too late to affect it, so they are not restricted.
"""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Iterator
from itertools import islice

from .sql_ddl import Relation, read_ddl
from .sql_do_blocks import read_do_block
from .sql_scope import qualify_ddl
from .sql_tokens import PLPGSQL_TOKEN, Lines, Token, dialect_patterns, is_symbol, read_name, word_at

# The guard must be complete within this many tokens of the block.
MAX_GUARD_TOKENS = 50_000

_LITERAL = re.compile(r"'([^'\\]*)'")
_TABLE_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_$]{0,62}")  # PostgreSQL cuts longer names.
# A variable with the name of a catalog column makes the query ambiguous.
_CATALOG_COLUMNS = frozenset(
    "table_catalog table_schema table_name table_type self_referencing_column_name reference_generation "
    "user_defined_type_catalog user_defined_type_schema user_defined_type_name is_insertable_into is_typed "
    "commit_action".split()
)
# One entry per token: ``:name`` is a variable, the same one at every use, and ``?`` is a string literal.
_GUARD = (
    "IF :schema IS NOT NULL AND :schema ! = '' THEN "
    "SELECT EXISTS ( SELECT 1 FROM INFORMATION_SCHEMA . TABLES "
    "WHERE TABLE_SCHEMA = :schema AND TABLE_NAME = :table ) INTO :found ; "
    "ELSE SELECT EXISTS ( SELECT 1 FROM INFORMATION_SCHEMA . TABLES "
    "WHERE TABLE_NAME = :table ) INTO :found ; END IF ; "
    "IF :mode = ? AND NOT :found THEN CREATE TABLE"
).split()


def catalog_fallbacks(text: str, default_schema: str, *, on_limit=None) -> dict[int, tuple[str, ...]]:
    """Map the line of each guarded CREATE TABLE to the comparison keys of its schema and table.

    ``default_schema`` applies to unqualified names until the text changes its search path.
    A line that starts more than one CREATE TABLE is omitted, because it does not identify a statement.
    """
    if "information_schema" not in text.lower():
        return {}
    lines = Lines(text)
    guarded = {}
    for tokens in _blocks(text, on_limit):
        if found := _guarded_create(tokens):
            create, name = found
            guarded[lines.at(create.start)] = name
    if not guarded:
        return {}
    declared: dict[int, list[tuple[str, ...]]] = defaultdict(list)
    for item in qualify_ddl(text, read_ddl(text), default_schema=default_schema):
        if isinstance(item, Relation) and item.kind == "table" and item.start in guarded:
            declared[item.start].append(tuple(part.key for part in item.name))
    return {line: name for line, name in guarded.items() if declared[line] == [name]}


def _blocks(text: str, on_limit=None) -> Iterator[list[Token]]:
    """Yield the first tokens of every readable PL/pgSQL DO body, with their offsets in ``text``."""
    scan, _ = dialect_patterns(text)
    position = 0
    while match := scan.search(text, position):
        position = match.end()
        if match[0].startswith("/*") and "/*" in match[0][2:]:
            return  # PostgreSQL nests comments, so the end of this one is unknown.
        if match.lastgroup != "do" or (block := read_do_block(text, position)) is None:
            continue
        # A readable block has a dollar-quoted body, and only comments and its language can precede that.
        body = next(m for m in PLPGSQL_TOKEN.finditer(text, position, block.end) if m[0].startswith("$"))
        delimiter = body[0][: body[0].index("$", 1) + 1]
        matches = PLPGSQL_TOKEN.finditer(text, body.start() + len(delimiter), body.end() - len(delimiter))
        tokens = (Token(m.lastgroup or "other", m[0], m.start(), m.end()) for m in matches if m.lastgroup != "skip")
        prefix = list(islice(tokens, MAX_GUARD_TOKENS))
        if on_limit and next(tokens, None) is not None:
            on_limit()
        yield prefix
        position = block.end


def _guarded_create(tokens: list[Token]) -> tuple[Token, tuple[str, str]] | None:
    """Return the CREATE keyword and the checked name if the block starts with the complete guard."""
    declared = _declarations(tokens)
    if declared is None:
        return None
    variables, start = declared
    names = _match_guard(tokens[start : start + len(_GUARD)])
    if names is None or variables.get(names[":found"]) != ("BOOLEAN", ""):
        return None
    (schema_type, schema), (table_type, table), (mode_type, _) = (
        variables.get(names[role], ("", "")) for role in (":schema", ":table", ":mode")
    )
    if not schema_type == table_type == mode_type == "TEXT":
        return None
    if not (_TABLE_NAME.fullmatch(schema) and _TABLE_NAME.fullmatch(table)):
        return None
    first = start + len(_GUARD)
    name, after = read_name(tokens, first)
    if len(name) not in (1, 2) or not is_symbol(tokens, after, "("):
        return None
    written = tokens[first:after:2]  # Without the dot.
    if not all(map(_names_value, written, (schema, table)[-len(written) :])):
        return None
    end = next((index for index in range(after, len(tokens)) if is_symbol(tokens, index, ";")), len(tokens))
    # A foreign key may be installed immediately after the guarded declaration.
    while (word_at(tokens, end + 1), word_at(tokens, end + 2)) == ("ALTER", "TABLE"):
        target, index = read_name(tokens, end + 3)
        if not target or (word_at(tokens, index), word_at(tokens, index + 1)) != ("ADD", "CONSTRAINT"):
            return None
        if (word_at(tokens, index + 3), word_at(tokens, index + 4)) != ("FOREIGN", "KEY"):
            return None
        end = next((i for i in range(index, len(tokens)) if is_symbol(tokens, i, ";")), len(tokens))
    if (word_at(tokens, end + 1), word_at(tokens, end + 2)) != ("END", "IF") or not is_symbol(tokens, end + 3, ";"):
        return None
    return tokens[first - 2], (_key(schema), _key(table))


def _declarations(tokens: list[Token]) -> tuple[dict[str, tuple[str, str]], int] | None:
    """Read the type and literal value of every variable; return the index after BEGIN as well."""
    if word_at(tokens, 0) != "DECLARE":
        return None
    variables: dict[str, tuple[str, str]] = {}
    index = 1
    while word_at(tokens, index) != "BEGIN":
        name, kind, value = word_at(tokens, index).lower(), word_at(tokens, index + 1), ""
        if not name or name in variables or name in _CATALOG_COLUMNS or kind not in ("TEXT", "BOOLEAN", "RECORD"):
            return None
        index += 2
        if kind == "TEXT":
            assigned = is_symbol(tokens, index, ":") and is_symbol(tokens, index + 1, "=") and index + 2 < len(tokens)
            literal = _LITERAL.fullmatch(tokens[index + 2].text) if assigned else None
            if literal is None:
                return None
            value = literal[1]
            index += 3
        if not is_symbol(tokens, index, ";"):
            return None
        variables[name] = kind, value
        index += 1
    return variables, index + 1


def _match_guard(tokens: list[Token]) -> dict[str, str] | None:
    """Return the variable of each role if the tokens are the guard."""
    if len(tokens) != len(_GUARD):
        return None
    names: dict[str, str] = {}
    for expected, token in zip(_GUARD, tokens, strict=True):
        if expected[0] == ":":
            variable = token.text.lower()
            matches = token.kind == "word" and names.setdefault(expected, variable) == variable
        elif expected == "?":
            matches = _LITERAL.fullmatch(token.text) is not None
        else:
            matches = token.text.upper() == expected
        if not matches:
            return None
    return names


def _names_value(token: Token, value: str) -> bool:
    """Tell whether PostgreSQL stores the written identifier as exactly ``value``."""
    return token.text == f'"{value}"' or (token.kind == "word" and token.text.lower() == value)


def _key(value: str) -> str:
    """Return the comparison key of a stored name. An all-uppercase name never equals a declared key."""
    return value if value == value.lower() else f'"{value}"'


__all__ = ["catalog_fallbacks"]


def baseline_initializers(text: str) -> set[tuple[int, str]]:
    """Identify a baseline's intended table shape, not proof of its live schema or existence."""
    prefix = "BEGIN PERFORM * FROM INFORMATION_SCHEMA . TABLES WHERE UPPER ( TABLE_NAME ) = UPPER (".split()
    suffix = ") ; IF NOT FOUND THEN CREATE TABLE".split()
    lines = Lines(text)
    found = set()
    for tokens in _blocks(text):
        literal = len(prefix)
        first = literal + 1 + len(suffix)
        if len(tokens) <= first or [t.text.upper() for t in tokens[:literal]] != prefix:
            continue
        if [t.text.upper() for t in tokens[literal + 1:first]] != suffix:
            continue
        value = _LITERAL.fullmatch(tokens[literal].text)
        name, after = read_name(tokens, first)
        if (value and _TABLE_NAME.fullmatch(value[1]) and len(name) == 1
                and name[0].key == value[1].lower() and is_symbol(tokens, after, "(")):
            found.add((lines.at(tokens[first - 2].start), name[0].key))
    return found
