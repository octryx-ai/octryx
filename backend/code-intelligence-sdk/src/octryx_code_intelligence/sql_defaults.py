"""Column dependencies of SQL Server ADD CONSTRAINT ... DEFAULT ... FOR clauses."""

from __future__ import annotations

from .sql_tokens import Identifier, Token, is_symbol, read_identifier, word_at


def default_target(action: list[Token], start: int) -> Identifier | None:
    """Only accept the final FOR identifier. Quoted strings and default expressions stay opaque."""
    if word_at(action, start) == "CONSTRAINT":
        if len(action) <= start + 1 or not read_identifier(action[start + 1]):
            return None
        start += 2
    if word_at(action, start) != "DEFAULT":
        return None
    depth = 0
    for i in range(start + 1, len(action) - 1):
        depth += is_symbol(action, i, "(") - is_symbol(action, i, ")")
        if depth == 0 and word_at(action, i) == "FOR" and i > start + 1:
            return read_identifier(action[i + 1])
        if depth == 0 and word_at(action, i) in {"END", "BEGIN", "UPDATE", "DELETE", "SET", "IF", "PRINT"}:
            break
    return None
