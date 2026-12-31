"""Standalone assignment of a function to a member declares a callback, not a call by its installer."""

from __future__ import annotations

import re
from dataclasses import dataclass

from ..contract_script_tokens import Token, script_tokens
from .graph_primitives import CALL_KEYWORDS, symbol_id

_MEMBER = re.compile(r"(?m)^[ \t]*[\w$]+(?:[ \t]*\.[ \t]*[\w$]+)+[ \t]*=[ \t]*(?:async\b|function\b|\(|[\w$]+\s*=>)")
_PAIRS = {"(": ")", "{": "}", "[": "]"}
_BEFORE_TYPE = frozenset({":", "|", "&", "<", ",", "=", "?", "extends", "is"})


@dataclass(frozen=True)
class Callback:
    name: str
    start: int
    end: int
    calls: tuple[tuple[str, int, bool], ...]

    def key(self, path: str) -> str:
        return symbol_id(path, self.name, self.start)


def _pairs(tokens: list[Token]) -> dict[int, int]:
    stack: list[int] = []
    pairs: dict[int, int] = {}
    for index, token in enumerate(tokens):
        if token.value in _PAIRS:
            stack.append(index)
        elif token.value in _PAIRS.values():
            if not stack or _PAIRS[tokens[stack[-1]].value] != token.value:
                return {}
            opening = stack.pop()
            pairs[opening] = index
            pairs[index] = opening
    return {} if stack else pairs


def _header(tokens: list[Token], pairs: dict[int, int], start: int) -> tuple[str, int] | None:
    """A complete statement on its own lines lets the line-based graph assign the body unambiguously."""
    if tokens[start].kind != "name" or (start and tokens[start - 1].line == tokens[start].line):
        return None
    index = start + 1
    while index + 1 < len(tokens) and tokens[index].value == "." and tokens[index + 1].kind == "name":
        index += 2
    if index == start + 1 or index >= len(tokens) or tokens[index].value != "=":
        return None
    name = "".join(t.value for t in tokens[start:index])
    index += 1
    if index < len(tokens) and tokens[index].value == "async":
        index += 1
    traditional = index < len(tokens) and tokens[index].value == "function"
    index += int(traditional)
    if index >= len(tokens):
        return None
    if tokens[index].value == "(":
        index = pairs[index] + 1
    elif not traditional and tokens[index].kind == "name":
        index += 1
    else:
        return None
    if not traditional:
        if [t.value for t in tokens[index : index + 2]] != ["=", ">"]:
            return None
        index += 2
    if index >= len(tokens) or tokens[index].value != "{":
        return None
    end = pairs[index]
    after = end + 1
    if after < len(tokens) and tokens[after].value == ";":
        after += 1
    if after < len(tokens) and tokens[after].line == tokens[end].line:
        return None
    return name, index


def _parameters(tokens: list[Token], pairs: dict[int, int], brace: int) -> set[str]:
    end = brace - 1
    if end >= 1 and tokens[end].value == ">" and tokens[end - 1].value == "=":
        end -= 2
        if end >= 0 and tokens[end].kind == "name":
            return {tokens[end].value}
    # A return type may come between the closing parenthesis and the body.
    while end >= 0 and tokens[end].value not in (")", ";", "{", "}", "="):
        end -= 1
    if end < 0 or tokens[end].value != ")":
        return set()
    return {token.value for token in tokens[pairs[end] + 1 : end] if token.kind == "name"}


def _after_expression(tokens: list[Token], pairs: dict[int, int], i: int, end: int) -> int:
    """An arrow expression ends at the enclosing argument, list or statement boundary."""
    if i < end and tokens[i].value == "{":
        return pairs[i] + 1
    while i < end and tokens[i].value not in (",", ";", ")", "]", "}"):
        i = pairs[i] + 1 if tokens[i].value in _PAIRS else i + 1
    return i


def _starts_definition(tokens: list[Token], i: int) -> bool:
    """``function`` and ``class`` are also valid property names."""
    following = tokens[i + 1]
    return (
        tokens[i].value in ("function", "class")
        and tokens[i - 1].value != "."
        and (following.kind == "name" or following.value in ("(", "{", "*", "<"))
    )


def _after_definition(tokens: list[Token], pairs: dict[int, int], i: int, end: int) -> int:
    """Skip a nested function or class. A brace in type position belongs to its head, not to its body."""
    i += 1
    while i < end and tokens[i].value != ";":
        if tokens[i].value == "{":
            before = tokens[i - 1].value
            arrow = before == ">" and tokens[i - 2].value == "="
            if not arrow and before not in _BEFORE_TYPE:
                return pairs[i] + 1
        i = pairs[i] + 1 if tokens[i].value in _PAIRS else i + 1
    return i


def _calls(tokens: list[Token], pairs: dict[int, int], start: int, end: int, shadowed: set[str]):
    """Only simple references in this body. A nested function owns its own calls."""
    i = start + 1
    caught: list[tuple[int, set[str]]] = []  # end of each open catch block, and the names it binds
    while i < end:
        while caught and caught[-1][0] < i:
            caught.pop()
        token = tokens[i]
        if token.value == "=" and tokens[i + 1].value == ">":
            i = _after_expression(tokens, pairs, i + 2, end)
            continue
        if _starts_definition(tokens, i):
            i = _after_definition(tokens, pairs, i, end)
            continue
        # ``promise.catch(...)`` is an ordinary call.
        if token.value == "catch" and tokens[i + 1].value == "(" and tokens[i - 1].value != ".":
            closing = pairs[i + 1]
            if tokens[closing + 1].value == "{":
                names = {item.value for item in tokens[i + 2 : closing] if item.kind == "name"}
                caught.append((pairs[closing + 1], names))
            i = closing + 1
            continue
        if token.kind == "name" and token.value not in CALL_KEYWORDS and tokens[i + 1].value == "(":
            after = pairs[i + 1] + 1
            if after < end and tokens[after].value == "{":
                i = pairs[after] + 1
                continue
            if tokens[i - 1].value not in (".", "#", "new", "function"):
                hidden = token.value in shadowed or any(token.value in names for _, names in caught)
                yield token.value, token.line, hidden
        i += 1


def script_callbacks(text: str) -> list[Callback]:
    if not _MEMBER.search(text):
        return []
    try:
        tokens = script_tokens(text)
    except ValueError:
        return []
    pairs = _pairs(tokens)
    if not pairs:
        return []
    # The file-level resolver cannot prove that a declaration in a different block is visible here.
    depth = 0
    inner = set()
    for i, token in enumerate(tokens[:-1]):
        depth += (token.value == "{") - (token.value == "}")
        if depth and token.value in ("function", "class", "let", "const", "var"):
            inner.add(tokens[i + 1].value)
        # Later declarators in a list have no repeated let/const/var keyword.
        if depth and token.value == "," and i + 2 < len(tokens) and tokens[i + 2].value in ("=", ":"):
            inner.add(tokens[i + 1].value)
    scopes: list[set[str]] = []
    result = []
    for i, token in enumerate(tokens):
        if token.value == "{":
            scopes.append(_parameters(tokens, pairs, i))
        elif token.value == "}":
            scopes.pop()
        elif header := _header(tokens, pairs, i):
            name, opening = header
            closing = pairs[opening]
            shadowed = inner.union(*scopes, _parameters(tokens, pairs, opening))
            calls = tuple(_calls(tokens, pairs, opening, closing, shadowed))
            result.append(Callback(name, token.line, tokens[closing].line, calls))
    return result
