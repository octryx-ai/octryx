"""Tokenize T-SQL batches and check the column definitions that a script adds dynamically."""

from __future__ import annotations

import re
from collections.abc import Iterator

from .sql_tokens import MAX_STATEMENT_TOKENS, Token, word_at

STATEMENT_STARTS = frozenset(
    "ALTER BEGIN BREAK CLOSE COMMIT CONTINUE CREATE DEALLOCATE DECLARE DELETE DENY DROP END EXEC EXECUTE FETCH GRANT "
    "IF INSERT MERGE OPEN PRINT RAISERROR RETURN REVOKE ROLLBACK SAVE SELECT SET THROW TRUNCATE UPDATE USE WAITFOR "
    "WHILE WITH".split()
)

# Double quotes are "ambiguous": QUOTED_IDENTIFIER decides whether they hold a name or a string.
_TOKEN = re.compile(
    r"(?P<skip>\s+|--[^\n]*)|(?P<comment>/\*)|(?P<string>N?'[^']*+(?:''[^']*+)*+')"
    r"|(?P<name>\[[^\]]*+(?:\]\][^\]]*+)*+\])|(?P<ambiguous>\"[^\"]*+(?:\"\"[^\"]*+)*+\")|(?P<broken>N?'|[\[\"])"
    r"|(?P<variable>@@?[\w#$]+)|(?P<word>(?:[^\W\d]|\#)[\w@#$]*)|(?P<number>\d[\w.]*)|(?P<other>.)",
    re.DOTALL | re.IGNORECASE,
)
_COMMENT_EDGE = re.compile(r"/\*|\*/")
_AFTER_GO = re.compile(r"[ \t\r]*(?:\d+[ \t\r]*)?(?:--[^\n]*)?(?:\n|\Z)")
_NUMBER = re.compile(r"\d{1,18}(?:\.\d{1,18})?", re.ASCII)

_PLAIN_TYPES = frozenset(
    "BIGINT INT INTEGER SMALLINT TINYINT BIT MONEY SMALLMONEY REAL DATE DATETIME SMALLDATETIME UNIQUEIDENTIFIER XML "
    "TEXT NTEXT IMAGE SQL_VARIANT ROWVERSION TIMESTAMP HIERARCHYID GEOGRAPHY GEOMETRY SYSNAME".split()
)
# The smallest and the largest size of each type that takes one.
_SIZED_TYPES = {
    **dict.fromkeys(("CHAR", "VARCHAR", "BINARY", "VARBINARY"), (1, 8000)),
    **dict.fromkeys(("NCHAR", "NVARCHAR"), (1, 4000)),
    **dict.fromkeys(("DECIMAL", "NUMERIC", "DEC"), (1, 38)),
    **dict.fromkeys(("TIME", "DATETIME2", "DATETIMEOFFSET"), (0, 7)),
    "FLOAT": (1, 53),
}
_MAX_TYPES = frozenset(("VARCHAR", "NVARCHAR", "VARBINARY"))
_SCALED_TYPES = frozenset(("DECIMAL", "NUMERIC", "DEC"))
# A variable with an equals sign after one of these is compared, not assigned.
_COMPARISONS = frozenset(("WHERE", "AND", "OR", "IF", "NOT", "ON", "WHEN", "WHILE", "HAVING", "("))
_NOT_COLUMNS = STATEMENT_STARTS | frozenset("AS CASE FROM NOT NULL PERSISTED".split())
_MAX_DEPTH = 16


class OtherShapeError(ValueError):
    """The tokens are not the statement that the caller recognizes."""


def require(condition: object) -> None:
    if not condition:
        raise OtherShapeError


def _tokens(text: str) -> Iterator[Token]:
    """Yield the tokens, with the kind ``go`` for a batch separator. A ``broken`` token is the last one."""
    position = previous = 0
    while match := _TOKEN.match(text, position):
        kind, start, position = match.lastgroup or "other", match.start(), match.end()
        if kind == "skip":
            continue
        if kind == "comment":
            position = _comment_end(text, start)
            kind = "broken" if position < 0 else "skip"
        elif kind == "word" and match[0].upper() == "GO":
            # The separator is the only code on its line.
            if (previous == 0 or "\n" in text[previous:start]) and _AFTER_GO.match(text, position):
                kind = "go"
        if kind != "skip":
            yield Token(kind, match[0], start, position)
        if kind == "broken":
            return
        previous = position


def _comment_end(text: str, start: int) -> int:
    """Return the end of a block comment, which nests in T-SQL, or -1."""
    depth = 0
    for edge in _COMMENT_EDGE.finditer(text, start):
        depth += 1 if edge[0] == "/*" else -1
        if depth == 0:
            return edge.end()
    return -1


def read_batches(text: str, on_limit=None) -> Iterator[list[Token]]:
    """Yield the tokens between GO lines. A long batch is skipped, and reported if it mentions a cursor."""
    batch: list[Token] = []
    cut = cursor = False
    for token in _tokens(text):
        if token.kind == "broken":
            return
        if token.kind == "go":
            if batch and not cut:
                yield batch
            batch, cut, cursor = [], False, False
            continue
        cursor = cursor or token.text.upper() == "CURSOR"
        cut = cut or len(batch) >= MAX_STATEMENT_TOKENS
        if not cut:
            batch.append(token)
        elif cursor and on_limit:
            on_limit()
            on_limit = None  # One report is enough for a text.
    if batch and not cut:
        yield batch


def name_key(token: Token) -> str | None:
    if token.kind == "word":
        return token.text.lower()
    return token.text[1:-1].replace("]]", "]").lower() if token.kind == "name" else None


def written_variables(tokens: list[Token]) -> set[str]:
    """Return every variable that the batch may assign, erring on the side of too many."""
    written, into = set(), False
    for index, token in enumerate(tokens):
        if token.kind != "variable":
            into = word_at(tokens, index) == "INTO" or (into and token.text == ",")
            continue
        following = [part.text for part in tokens[index + 1 : index + 3]]
        assigned = following[:1] == ["="] or (following[1:] == ["="] and following[0] in "+-*/%&^|")
        compared = index > 0 and tokens[index - 1].text.upper() in _COMPARISONS
        if into or (assigned and not compared) or word_at(tokens, index + 1) in ("OUTPUT", "OUT"):
            written.add(token.text.lower())
    return written


def cursor_uses(tokens: list[Token]) -> dict[str, list[int]]:
    """Return the positions of the statements that declare or use each cursor."""
    uses: dict[str, list[int]] = {}
    for index in range(len(tokens)):
        word, at = word_at(tokens, index), index + 1
        if word == "FETCH":
            at = next((after + 1 for after in range(at, at + 5) if word_at(tokens, after) == "FROM"), at)
        elif word == "DECLARE" and word_at(tokens, index + 2) != "CURSOR":
            continue
        elif word not in ("DECLARE", "OPEN", "CLOSE", "DEALLOCATE"):
            continue
        at += word_at(tokens, at) == "GLOBAL"
        if at < len(tokens) and (name := name_key(tokens[at])) is not None:
            uses.setdefault(name, []).append(index)
    return uses


def literal_text(token: Token) -> str:
    """Return the value of a string literal that neither the client nor the code page can change."""
    require(token.kind == "string")
    national = token.text[0] != "'"
    value = token.text[1 + national : -1].replace("''", "'")
    # A backslash can continue a line and sqlcmd replaces $(name).
    require("\\" not in value and "$(" not in value and (national or value.isascii()))
    return value


class Reader:
    """Consume the expected tokens in order or raise ``OtherShapeError``."""

    def __init__(self, tokens: list[Token], index: int = 0) -> None:
        self._tokens, self.index = tokens, index

    @property
    def last(self) -> Token:
        return self._tokens[self.index - 1]

    def take(self, *kinds: str) -> Token:
        require(self.index < len(self._tokens))
        token = self._tokens[self.index]
        require(not kinds or token.kind in kinds)
        self.index += 1
        return token

    def accept(self, *expected: str) -> bool:
        """Consume the tokens if all of them follow. Delimited text keeps its delimiters, so it never matches."""
        following = self._tokens[self.index : self.index + len(expected)]
        if [token.text.upper() for token in following] != list(expected):
            return False
        self.index += len(expected)
        return True

    def expect(self, expected: str) -> None:
        """Consume the space-separated tokens. A semicolon is optional, as in T-SQL."""
        for text in expected.split():
            require(self.accept(text) or text == ";")

    def row(self) -> tuple[list[Token | None], int, int]:
        """Read a parenthesized list of string literals and NULL, with its start and end."""
        self.expect("(")
        start, values = self.last.start, []
        while not values or self.accept(","):
            values.append(None if self.accept("NULL") else self.take("string"))
        self.expect(")")
        return values, start, self.last.end

    def name(self) -> str:
        return name_key(self.take("word", "name")) or ""

    def names(self) -> list[str]:
        names = [self.name()]
        while self.accept(","):
            names.append(self.name())
        return names

    def variable(self) -> str:
        return self.take("variable").text.lower()

    def text(self) -> str:
        return literal_text(self.take("string"))

    def number(self) -> int:
        digits = self.take("number").text
        require(digits.isascii() and digits.isdecimal() and len(digits) <= 5)
        return int(digits)

    def exhausted(self) -> bool:
        return self.index >= len(self._tokens)

    def at_end(self) -> bool:
        """Tell whether the statement ends here; T-SQL does not need a semicolon."""
        if self.exhausted() or self._tokens[self.index].text == ";":
            return True
        return word_at(self._tokens, self.index) in STATEMENT_STARTS


def is_column_definition(text: str) -> bool:
    """Accept a built-in type with NULL or NOT NULL, or a computed column with a simple expression."""
    if "--" in text or "/*" in text:
        return False
    tokens = list(_tokens(text))
    reader = Reader(tokens)
    try:
        if reader.accept("AS"):
            _expression(reader, 0)
            if reader.accept("PERSISTED"):
                reader.accept("NOT", "NULL")
        else:
            _type(reader)
            if not reader.accept("NOT", "NULL"):
                reader.accept("NULL")
        reader.accept(";")
    except OtherShapeError:
        return False
    return reader.exhausted()


def _type(reader: Reader) -> None:
    kind = reader.name().upper()
    if kind in _PLAIN_TYPES:
        return
    require(kind in _SIZED_TYPES)
    if not reader.accept("("):
        return
    if kind not in _MAX_TYPES or not reader.accept("MAX"):
        smallest, largest = _SIZED_TYPES[kind]
        size = reader.number()
        require(smallest <= size <= largest)
        if kind in _SCALED_TYPES and reader.accept(","):
            require(reader.number() <= size)
    reader.expect(")")


def _expression(reader: Reader, depth: int) -> None:
    require(depth <= _MAX_DEPTH)
    _operand(reader, depth + 1)
    while any(reader.accept(operator) for operator in "+-*/%"):
        _operand(reader, depth + 1)


def _operand(reader: Reader, depth: int) -> None:
    if reader.accept("("):
        _expression(reader, depth)
    elif reader.accept("LEFT", "(") or reader.accept("RIGHT", "("):
        _expression(reader, depth)
        reader.expect(",")
        wrapped = reader.accept("(")
        reader.number()
        if wrapped:
            reader.expect(")")
    elif reader.accept("CONVERT", "("):
        _type(reader)
        reader.expect(",")
        _expression(reader, depth)
        if reader.accept(","):
            reader.number()
    elif reader.accept("CAST", "("):
        _expression(reader, depth)
        reader.expect("AS")
        _type(reader)
    else:
        token = reader.take("word", "name", "number", "string")
        if token.kind == "number":
            require(_NUMBER.fullmatch(token.text))
        elif token.kind == "string":
            literal_text(token)
        else:
            require(token.text.upper() not in _NOT_COLUMNS)
        return
    reader.expect(")")
