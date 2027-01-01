"""Small JavaScript and TypeScript tokenizer, so text inside comments and strings is never a call."""

from __future__ import annotations

import re
from dataclasses import dataclass

__all__ = ["Token", "script_tokens"]

MAX_TEMPLATE_NESTING = 20

_NAME = re.compile(r"[A-Za-z_$][A-Za-z0-9_$]*")
_NUMBER = re.compile(r"[0-9][A-Za-z0-9_.]*")
_STRING = re.compile(r'"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'', re.DOTALL)
_COMMENT = re.compile(r"//[^\n]*|/\*.*?\*/", re.DOTALL)
_REGEX = re.compile(r"/(?:\\.|\[(?:\\.|[^\]\\\n])*\]|[^/\\\n\[])+/[A-Za-z]*")
_BEFORE_REGEX = frozenset({"return", "typeof", "case", "in", "of", "delete", "void", "throw", "await", "yield"})


@dataclass(frozen=True, slots=True)
class Token:
    """``kind`` is name, text, punct or other. Text keeps its literal parts and None per interpolation."""

    kind: str
    value: str
    line: int
    parts: tuple[str | None, ...] = ()


def _expression_end(text: str, position: int, nesting: int) -> int:
    if nesting >= MAX_TEMPLATE_NESTING:
        raise ValueError("template nesting limit reached")
    level = 1
    while position < len(text):
        char = text[position]
        if char == "`":
            position, _ = _template(text, position, nesting + 1)
            continue
        if match := (_STRING.match(text, position) or _COMMENT.match(text, position)):
            position = match.end()
            continue
        level += (char == "{") - (char == "}")
        position += 1
        if not level:
            return position
    raise ValueError("unterminated template expression")


def _template(text: str, start: int, nesting: int = 0) -> tuple[int, tuple[str | None, ...]]:
    parts: list[str | None] = []
    position = mark = start + 1
    while position < len(text):
        if text[position] == "\\":
            position += 2
        elif text[position] == "`":
            return position + 1, (*parts, text[mark:position])
        elif text.startswith("${", position):
            parts += [text[mark:position], None]
            position = mark = _expression_end(text, position + 2, nesting)
        else:
            position += 1
    raise ValueError("unterminated template literal")


def _starts_regex(previous: Token | None) -> bool:
    if previous is None:
        return True
    if previous.kind == "punct":
        return previous.value not in ")]}<"
    return previous.kind == "name" and previous.value in _BEFORE_REGEX


def script_tokens(text: str) -> list[Token]:
    """Raise ValueError when a comment or template does not end."""
    tokens: list[Token] = []
    position, line = 0, 1
    while position < len(text):
        char = text[position]
        end = position + 1
        token = None
        if char.isspace():
            pass
        elif match := _COMMENT.match(text, position):
            end = match.end()
        elif text.startswith("/*", position):
            raise ValueError("unterminated comment")
        elif char == "`":
            end, parts = _template(text, position)
            token = Token("text", "", line, parts)
        elif match := _STRING.match(text, position):
            end = match.end()
            token = Token("text", "", line, (match[0][1:-1],))
        elif match := _NAME.match(text, position):
            end = match.end()
            token = Token("name", match[0], line)
        elif match := _NUMBER.match(text, position):
            end = match.end()
            token = Token("other", "", line)
        elif char == "/" and _starts_regex(tokens[-1] if tokens else None) and (match := _REGEX.match(text, position)):
            end = match.end()
            token = Token("other", "", line)
        else:
            token = Token("punct", char, line)
        if token is not None:
            tokens.append(token)
        line += text.count("\n", position, end)
        position = end
    return tokens
