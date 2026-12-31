"""Value capacity and loop bindings for literal T-SQL cursor analysis."""

from typing import NamedTuple

from .sql_cursor_tokens import literal_text, require
from .sql_tokens import Token


class Variable(NamedTuple):
    kind: str
    capacity: int  # In UTF-16 units; zero unless the type holds text of variable length.
    value: Token | None
    index: int  # Of its DECLARE keyword.

    def fit(self, literal: Token) -> str:
        """Return the text if the variable holds all of it."""
        value = literal_text(literal)
        require(len(value.encode("utf-16-le", "surrogatepass")) // 2 <= self.capacity)
        require(value.isascii() or self.kind != "VARCHAR")
        return value


class Loop(NamedTuple):
    fetched: list[str]
    schema: str
    table: str
    used: tuple[str, str, str]  # The variables for the name, the type and the options of a column.
    literals: list[str]
    sql: str
    end: int
