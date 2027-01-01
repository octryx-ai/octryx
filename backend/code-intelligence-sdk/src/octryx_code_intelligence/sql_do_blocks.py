"""Find the literal DDL statements of PostgreSQL ``DO`` blocks without running them.

Only a dollar-quoted PL/pgSQL body with one complete ``[DECLARE ...] BEGIN ... END`` block is read.
A block whose nesting cannot be followed is skipped as a whole.

Conditions are not evaluated: a statement counts in every branch, loop and exception handler.
``EXECUTE`` counts only with one ordinary string literal as its whole argument (see ``sql_execute``).
Other dynamic SQL and single-quoted bodies are not read.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from typing import NamedTuple

from .sql_tokens import PLPGSQL_TOKEN, Token

_COMPOUND = frozenset(("IF", "LOOP", "CASE"))
_THEN_HEADS = frozenset("IF ELSIF ELSEIF WHEN CASE".split())
_LOOP_HEADS = frozenset("FOR FOREACH WHILE".split())


class DoBlock(NamedTuple):
    # The CREATE or ALTER keyword of each literal statement, or the string literal of an EXECUTE statement.
    statements: list[Token]
    end: int


class _MalformedBlockError(ValueError):
    """The text is a PL/pgSQL DO statement that this module cannot follow."""


class _OtherStatementError(ValueError):
    """The text is not a PL/pgSQL DO statement, for example ``ON CONFLICT DO NOTHING``."""


def read_do_block(text: str, position: int, *, on_unreadable: Callable[[], None] | None = None) -> DoBlock | None:
    """Read the DO statement whose keyword ends at ``position``; None if it is not a readable block.

    ``on_unreadable`` is called if a PL/pgSQL block is skipped, because its declarations are then missing.
    """
    try:
        start, stop, end = _body(text, position)
        nesting = _Nesting()
        for token in _tokens(text, start, stop):
            nesting.accept(token)
        nesting.finish()
    except _OtherStatementError:
        return None
    except _MalformedBlockError:
        if on_unreadable is not None:
            on_unreadable()
        return None
    return DoBlock(nesting.statements, end)


def _tokens(text: str, start: int, stop: int) -> Iterator[Token]:
    for match in PLPGSQL_TOKEN.finditer(text, start, stop):
        kind = match.lastgroup or "other"
        if kind != "skip":
            yield Token(kind, match[0], match.start(), match.end())
        elif match[0].startswith("/*") and "/*" in match[0][2:]:
            # PostgreSQL nests comments, but the tokenizer ends them at the first terminator.
            raise _MalformedBlockError


def _body(text: str, position: int) -> tuple[int, int, int]:
    """Return the start and end of the body and the end of the statement."""
    body: tuple[int, int] | None = None
    quoted = language = expects_language = False
    end = len(text)
    for token in _tokens(text, position, len(text)):
        if expects_language:
            if token.text.strip("'\"").lower() != "plpgsql":
                raise _OtherStatementError
            expects_language = False
        elif token.text == ";":
            end = token.end
            break
        elif token.kind == "word" and token.text.upper() == "LANGUAGE" and not language:
            language = expects_language = True
        elif not quoted and token.kind == "string" and not token.text.startswith("["):
            quoted = True  # A single-quoted body is not read, but the language may still follow it.
            if token.text.startswith("$"):
                body = _inside_dollars(text, token)
        elif quoted or language:
            raise _MalformedBlockError
        else:
            raise _OtherStatementError
    if not (quoted or language):
        raise _OtherStatementError
    if body is None or expects_language:
        raise _MalformedBlockError
    return *body, end


def _inside_dollars(text: str, token: Token) -> tuple[int, int]:
    start = text.index("$", token.start + 1) + 1
    delimiter = text[token.start : start]
    stop = token.end - len(delimiter)
    if stop < start or not text.startswith(delimiter, stop):
        raise _MalformedBlockError
    return start, stop


class _Nesting:
    """Follow the nesting of one block and collect its CREATE, ALTER and static EXECUTE statements."""

    def __init__(self) -> None:
        self.statements: list[Token] = []
        # The first tokens after EXECUTE; two are enough to rule out a single literal.
        self._arguments: list[Token] = []
        self._open: list[str] = []
        # The first word of the current statement, or a marker for a label or a closed block.
        self._head = ""
        self._starts = True
        self._declaring = False
        self._ended = False

    def accept(self, token: Token) -> None:
        word = token.text.upper() if token.kind == "word" else ""
        if self._head == "END":
            self._close(word if word in _COMPOUND else "BEGIN")
            if word in _COMPOUND:
                return
        if self._head == "EXECUTE" and token.text != ";" and len(self._arguments) < 2:
            self._arguments.append(token)
        if self._ended:
            self._after_end(token)
        elif self._open and self._open[-1] == "EXPRESSION":
            self._in_case_expression(token, word)
        elif token.text == ";":
            if self._head in _THEN_HEADS or self._head in _LOOP_HEADS:
                raise _MalformedBlockError
            if self._head == "EXECUTE" and not self._declaring:
                self._finish_execute()
            self._head, self._starts = "", True
        elif self._starts:
            self._start(token, word)
        elif word == "CASE":
            self._open.append("EXPRESSION")
        elif word == "THEN" and self._head in _THEN_HEADS:
            self._starts = True
        elif word == "LOOP" and self._head in _LOOP_HEADS:
            self._open.append("LOOP")
            self._starts = True
        elif token.text == ">" and self._head in ("<", ">"):
            # The second bracket completes a <<label>>, which precedes a statement.
            self._starts = self._head == ">"
            self._head = ">"

    def finish(self) -> None:
        if self._head == "END":
            self._close("BEGIN")
        if not self._ended:
            raise _MalformedBlockError

    def _start(self, token: Token, word: str) -> None:
        self._head, self._starts = word or token.text, False
        if word == "BEGIN":
            self._open.append(word)
            self._declaring, self._starts = False, True
        elif word == "DECLARE":
            self._declaring = self._starts = True
        elif self._declaring or token.text == "<":
            return
        elif not self._open:
            raise _MalformedBlockError
        elif word in _COMPOUND:
            self._open.append(word)
            self._starts = word == "LOOP"
        elif word in ("ELSE", "EXCEPTION"):
            self._starts = True
        elif word in ("CREATE", "ALTER"):
            self.statements.append(token)
        elif word == "EXECUTE":
            self._arguments = []

    def _finish_execute(self) -> None:
        if len(self._arguments) == 1 and self._arguments[0].text.startswith("'"):
            self.statements.append(self._arguments[0])

    def _close(self, kind: str) -> None:
        if not self._open or self._open.pop() != kind:
            raise _MalformedBlockError
        self._head = "CLOSED"
        self._ended = not self._open

    def _in_case_expression(self, token: Token, word: str) -> None:
        if token.text == ";":
            raise _MalformedBlockError
        if word == "CASE":
            self._open.append("EXPRESSION")
        elif word == "END":
            self._open.pop()

    def _after_end(self, token: Token) -> None:
        """Allow only a label and one semicolon after the outer block."""
        if token.text == ";" and self._head in ("CLOSED", "LABEL"):
            self._head = ";"
        elif token.kind in ("word", "quoted") and self._head == "CLOSED":
            self._head = "LABEL"
        else:
            raise _MalformedBlockError
