"""Decode the static DDL literal of a PL/pgSQL ``EXECUTE`` statement without running it.

Only an ordinary single-quoted literal with one complete CREATE or ALTER statement is accepted. Text whose
meaning depends on server settings, parameters or an unclosed quote is rejected instead of guessed.
"""

from __future__ import annotations

import re

from .sql_tokens import PLPGSQL_TOKEN, STATEMENT_WORDS, Token

# A backslash depends on standard_conforming_strings, and U& names have their own escapes.
_AMBIGUOUS = re.compile(r"\\|(?<![\w$])U&['\"]", re.IGNORECASE)


def read_execute(literal: Token) -> str | None:
    """Return the statement in ``literal``, or None if it is not exactly one unambiguous statement.

    The result starts on the line of the literal and keeps every line break, so its lines map to the file.
    """
    if not literal.text.startswith("'") or _AMBIGUOUS.search(literal.text):
        return None
    statement = literal.text[1:-1].replace("''", "'")
    return statement if _is_single_definition(statement) else None


def _is_single_definition(text: str) -> bool:
    """Check in one pass that ``text`` is one closed CREATE or ALTER statement."""
    first = previous = ""
    depth = 0
    ended = query = False
    for match in PLPGSQL_TOKEN.finditer(text):
        kind, value = match.lastgroup or "other", match[0]
        if not _is_closed(kind, value):
            return False
        if kind == "skip":
            continue
        if ended or value == "$":  # A second statement or a parameter such as $1.
            return False
        word = value.upper() if kind == "word" else ""
        if not first:
            if word not in ("CREATE", "ALTER"):
                return False
            first = word
            continue
        elif value == ";":
            ended = True
        elif value == "(":
            depth += 1
        elif value == ")":
            depth -= 1
            if depth < 0:
                return False
        elif depth == 0:
            if word == "TABLE" and previous in ("DROP", "ALTER"):
                return False
            if value == "%" and not query and first == "CREATE":
                return False  # A placeholder in an object name cannot be resolved.
            if word == "AS" and first == "CREATE":
                query = True  # Only CREATE TABLE ... AS may continue with a top-level SELECT.
            elif word in STATEMENT_WORDS and not (word == "SELECT" and query):
                return False
        previous = word
    return bool(first) and depth == 0


def _is_closed(kind: str, value: str) -> bool:
    """Tell whether a comment or quoted token has its terminator; the tokenizer also accepts open ones."""
    if kind == "skip":
        if not value.startswith("/*"):
            return True
        # PostgreSQL nests comments, but the tokenizer ends them at the first terminator.
        return len(value) >= 4 and value.endswith("*/") and "/*" not in value[2:]
    if kind == "quoted":
        return value[0] == '"' and value.count('"') % 2 == 0
    if kind != "string" or value.startswith("["):
        return True
    if value.startswith("$"):
        delimiter = value[: value.index("$", 1) + 1]
        return len(value) >= 2 * len(delimiter) and value.endswith(delimiter)
    return value.count("'") % 2 == 0


__all__ = ["read_execute"]
