"""Tokenize SQL statements and read names, lists and line numbers from the tokens."""

from __future__ import annotations

import re
from collections.abc import Callable
from contextlib import contextmanager
from contextvars import ContextVar
from typing import NamedTuple

MAX_STATEMENT_TOKENS = 50_000
MAX_IDENTIFIER_CHARS = 128
MAX_NAME_PARTS = 4


_POSTGRES = ContextVar("postgres_identifiers", default=False)


@contextmanager
def postgres_identifiers(enabled: bool):
    """Preserve quoted uppercase names only for an explicitly PostgreSQL scan."""
    token = _POSTGRES.set(enabled)
    try:
        yield
    finally:
        _POSTGRES.reset(token)


class Identifier(NamedTuple):
    text: str
    # Comparison form: unquoted names ignore case, mixed-case double-quoted names do not.
    key: str


Name = tuple[Identifier, ...]


class Token(NamedTuple):
    kind: str
    text: str
    start: int
    end: int


_FLAGS = re.MULTILINE | re.DOTALL | re.IGNORECASE
_BACKTICK_TABLE = re.compile(r"\bCREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?`", re.IGNORECASE)
# Dollar tags are case-sensitive, unlike the keywords.
_DOLLAR = r"\$(?P<tag>(?:[A-Za-z_]\w*)?)\$(?:.*?\$(?-i:(?P=tag))\$|.*)"
_COMMENT = r"--[^\n]*|/\*(?:.*?\*/|.*)"
_BACKSLASH_STRING = r"'(?:[^'\\]|\\.|'')*+'?"
# An E prefix enables backslash escapes for a single literal.
_STRING = rf"(?<![\w$])E{_BACKSLASH_STRING}|'[^']*+(?:''[^']*+)*+'?"
_QUOTED = r'"[^"]*+(?:""[^"]*+)*+"?|`[^`]*+(?:``[^`]*+)*+`?'
_BRACKET_NAME = r"\[[^\]\n]+\]"
# PostgreSQL brackets hold array items, never a name. Items with quoted names or dollar strings are read token by token.
_ARRAY = rf"\[(?:{_COMMENT}|{_STRING}|[^\[\]'\"$])*+\]"


def _token_pattern(comment: str, string: str, quoted: str) -> re.Pattern[str]:
    return re.compile(
        rf"(?P<skip>\s+|{comment})|(?P<string>{string}|{_DOLLAR})|(?P<quoted>{quoted})"
        r"|(?P<word>[^\W\d][\w$#]*)|(?P<number>\d[\w.]*)|(?P<other>.)",
        _FLAGS,
    )


def _patterns(*, backslash: bool) -> tuple[re.Pattern[str], re.Pattern[str]]:
    comment = _COMMENT + (r"|\#[^\n]*" if backslash else "")
    string = _BACKSLASH_STRING if backslash else _STRING
    copy = r"^COPY\b[^;]{0,10000}\bFROM\s+STDIN\b[^;\n]*;(?:.*?^\\\.|.*)"
    scan = rf"{comment}|{string}|{_QUOTED}|{copy}|{_DOLLAR}|(?P<ddl>\b(?:CREATE|ALTER)\b)"
    if not backslash:
        scan += r"|(?<![\w$.])(?P<do>DO)(?![\w$])"
    return re.compile(scan, _FLAGS), _token_pattern(comment, string, f"{_QUOTED}|{_BRACKET_NAME}")


_STANDARD = _patterns(backslash=False)
_BACKSLASH = _patterns(backslash=True)
PLPGSQL_TOKEN = _token_pattern(_COMMENT, f"{_STRING}|{_ARRAY}", _QUOTED)

# A new statement also ends one that has no semicolon.
STATEMENT_WORDS = frozenset("CREATE GO INSERT SELECT EXEC".split())


def dialect_patterns(text: str) -> tuple[re.Pattern[str], re.Pattern[str]]:
    """Return the statement scanner and the tokenizer for the dialect of ``text``."""
    # Backtick-quoted tables identify the dialects in which a backslash escapes a quote.
    return _BACKSLASH if _BACKTICK_TABLE.search(text) else _STANDARD


class Lines:
    """Map offsets to lines, counting only the text between two consecutive requests."""

    def __init__(self, text: str, first: int = 1) -> None:
        self._text, self._offset, self._line = text, 0, first

    def at(self, offset: int) -> int:
        if offset >= self._offset:
            self._line += self._text.count("\n", self._offset, offset)
        else:
            self._line -= self._text.count("\n", offset, self._offset)
        self._offset = offset
        return self._line


def read_statement(
    pattern: re.Pattern[str], text: str, position: int, *, on_limit: Callable[[], None] | None = None
) -> tuple[list[Token], int]:
    tokens: list[Token] = []
    depth = 0
    for match in pattern.finditer(text, position):
        kind, value = match.lastgroup or "other", match[0]
        if kind == "skip":
            continue
        if value == ";":
            return tokens, match.end()
        if depth == 0 and len(tokens) > 1 and kind == "word" and value.upper() == "TABLE":
            if word_at(tokens, len(tokens) - 1) == "ALTER":
                return tokens[:-1], tokens[-1].start
        starts_next = depth == 0 and kind == "word" and value.upper() in STATEMENT_WORDS
        if tokens and (starts_next or len(tokens) >= MAX_STATEMENT_TOKENS):
            if not starts_next and on_limit is not None:
                on_limit()
            return tokens, match.start()
        if value == "(":
            depth += 1
        elif value == ")":
            depth = max(0, depth - 1)
        tokens.append(Token(kind, value, match.start(), match.end()))
    return tokens, len(text)


def word_at(tokens: list[Token], index: int) -> str:
    return tokens[index].text.upper() if index < len(tokens) and tokens[index].kind == "word" else ""


def is_symbol(tokens: list[Token], index: int, value: str) -> bool:
    return index < len(tokens) and tokens[index].kind == "other" and tokens[index].text == value


def skip_words(tokens: list[Token], index: int, *words: str) -> int:
    matches = all(word_at(tokens, index + offset) == word for offset, word in enumerate(words))
    return index + len(words) if matches else index


def read_identifier(token: Token) -> Identifier | None:
    if token.kind == "word":
        text, key = token.text, token.text.casefold()
    elif token.kind == "quoted" and len(token.text) > 2:
        quote = token.text[0]
        if token.text[-1] != ("]" if quote == "[" else quote):
            return None
        text = token.text[1:-1].replace(quote * 2, quote)
        exact = quote == '"' and text != text.lower() and (_POSTGRES.get() or text != text.upper())
        key = f'"{text}"' if exact else text.casefold()
    else:
        return None
    if not text.strip() or len(text) > MAX_IDENTIFIER_CHARS or not text.isprintable():
        return None
    return Identifier(text, key)


def read_name(tokens: list[Token], index: int) -> tuple[Name, int]:
    parts: list[Identifier] = []
    while index < len(tokens) and len(parts) < MAX_NAME_PARTS:
        part = read_identifier(tokens[index])
        if part is None:
            return (), index
        parts.append(part)
        index += 1
        if not is_symbol(tokens, index, "."):
            return tuple(parts), index
        index += 1
    return (), index


def read_group(tokens: list[Token], index: int) -> tuple[list[list[Token]], int]:
    """Split a parenthesized list at its own commas; return the index after the closing parenthesis."""
    items: list[list[Token]] = [[]]
    depth = 0
    while index < len(tokens):
        opened, closed = is_symbol(tokens, index, "("), is_symbol(tokens, index, ")")
        depth += opened - closed
        if closed and depth == 0:
            return [item for item in items if item], index + 1
        if depth == 1 and is_symbol(tokens, index, ","):
            items.append([])
        elif depth > 1 or not opened:
            items[-1].append(tokens[index])
        index += 1
    return [], index  # An unclosed list is incomplete, so nothing in it is trusted.


def column_names(items: list[list[Token]]) -> Name:
    """Keep plain columns, optionally with a prefix length or sort order; expressions are omitted."""
    names = []
    for item in items:
        name = read_identifier(item[0])
        plain = len(item) == 1 or item[1].kind in ("word", "quoted")
        prefix = is_symbol(item, 1, "(") and len(item) > 2 and item[2].kind == "number"
        if name and (plain or prefix):
            names.append(name)
    return tuple(names)
