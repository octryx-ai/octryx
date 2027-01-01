"""Prove a single local forwarding step in a module of named functions."""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Iterator
from dataclasses import dataclass

from .contract_model import Evidence, url_route
from .contract_script_tokens import Token


@dataclass(frozen=True)
class _Function:
    name: str
    parameter: str
    start: int
    end: int


def _functions(tokens: list[Token]) -> Iterator[_Function]:
    """Accept only module declarations. No function expressions, aliases or hidden outer scope."""
    i = 0
    values = [t.value for t in tokens]
    while i < len(tokens):
        for keyword in ("export", "async"):
            if values[i : i + 1] == [keyword]:
                i += 1
        if i + 3 >= len(tokens) or values[i] != "function" or tokens[i + 1].kind != "name" or values[i + 2] != "(":
            raise ValueError
        name = values[i + 1]
        i += 3
        parameter = ""
        if tokens[i].kind == "name":
            parameter = values[i]
            i += 1
            if values[i : i + 2] == [":", "string"]:
                i += 2
        if values[i : i + 1] != [")"]:
            raise ValueError
        i += 1
        if values[i : i + 1] == [":"] and i + 1 < len(tokens) and tokens[i + 1].kind == "name":
            i += 2
            if i + 2 < len(tokens) and values[i] == "<" and tokens[i + 1].kind == "name" and values[i + 2] == ">":
                i += 3
        if values[i : i + 1] != ["{"]:
            raise ValueError
        start = i + 1
        depth = 1
        i = start
        while i < len(tokens) and depth:
            depth += (values[i] == "{") - (values[i] == "}")
            i += 1
        if depth:
            raise ValueError
        yield _Function(name, parameter, start, i - 1)


def _literal(token: Token) -> bool:
    return token.kind == "text" and len(token.parts) == 1


def _options(tokens: list[Token], i: int, end: int, *, headers: bool = False) -> int:
    """Allow static credentials and headers only, preserving the default GET method."""
    if i >= end or tokens[i].value != "{":
        raise ValueError
    i += 1
    while i + 2 < end and tokens[i].value != "}":
        key = tokens[i].value
        if tokens[i].kind != "name" or tokens[i + 1].value != ":":
            raise ValueError
        i += 2
        if not headers and key == "headers":
            i = _options(tokens, i, end, headers=True)
        elif (headers or key == "credentials") and _literal(tokens[i]):
            i += 1
        else:
            raise ValueError
        if i < end and tokens[i].value == ",":
            i += 1
        elif i < end and tokens[i].value != "}":
            raise ValueError
    if i >= end or tokens[i].value != "}":
        raise ValueError
    return i + 1


def _forward(tokens: list[Token], fn: _Function) -> int | None:
    i = fn.start
    if not fn.parameter or i + 3 >= fn.end:
        return None
    if tokens[i].value == "return" and tokens[i].line == tokens[i + 1].line:
        i += 1
    elif tokens[i].value == "const" and tokens[i + 1].kind == "name" and tokens[i + 2].value == "=":
        i += 3
    else:
        return None
    if tokens[i].value == "await":
        i += 1
    if i + 3 >= fn.end or [t.value for t in tokens[i : i + 3]] != ["fetch", "(", fn.parameter]:
        return None
    end = i + 3
    if tokens[end].value == ",":
        end = _options(tokens, end + 1, fn.end)
    if end >= fn.end or tokens[end].value != ")" or (end + 1 < fn.end and tokens[end + 1].value != ";"):
        return None
    return i


def _caller(tokens: list[Token], fn: _Function) -> tuple[str, Evidence] | None:
    body = tokens[fn.start : fn.end]
    if body and body[-1].value == ";":
        body.pop()
    if fn.parameter or len(body) != 5:
        return None
    keyword, callee, opening, literal, closing = body
    if (keyword.value, opening.value, closing.value) != ("return", "(", ")") or keyword.line != callee.line:
        return None
    if callee.kind != "name" or not _literal(literal):
        return None
    found = url_route(literal.parts, root_relative=True)
    if not found or not found[1]:
        return None
    return callee.value, Evidence("consumer", "GET", found[0], callee.line, True)


def forwarded_fetches(tokens: list[Token]) -> dict[int, list[Evidence]]:
    """Map fetch offsets to callers only when every reference to the helper is accounted for."""
    names = Counter(t.value for t in tokens if t.kind == "name")
    if names["fetch"] != 1:
        return {}
    calls: dict[str, list[Evidence]] = defaultdict(list)
    wrappers = {}
    try:
        for fn in _functions(tokens):
            if (offset := _forward(tokens, fn)) is not None:
                wrappers[fn.name] = offset
            elif caller := _caller(tokens, fn):
                calls[caller[0]].append(caller[1])
    except ValueError:
        return {}
    return {
        offset: calls[name] for name, offset in wrappers.items() if calls[name] and names[name] == len(calls[name]) + 1
    }
