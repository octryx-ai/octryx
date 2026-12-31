"""Scan JSON, YAML, INI and TOML text into scalars with key paths and line numbers."""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from dataclasses import dataclass

from .template_fields import ScanStopError

MAX_DEPTH = 64

# Every opening delimiter also matches when unterminated, so scanning stays linear.
_DOUBLE = r'"[^"\\]*+(?:\\.[^"\\]*+)*+'
_SINGLE = r"'[^']*+(?:''[^']*+)*+"
_QUOTED = re.compile(rf"{_DOUBLE}(?P<double>\"?)|{_SINGLE}(?P<single>'?)")
_JSON_TOKEN = re.compile(rf'{_DOUBLE}"?|//[^\n]*|/\*(?s:.*?\*/|.*)|[\[\]{{}},:]')
_FLOW_TOKEN = re.compile(
    rf"""{_DOUBLE}"?|{_SINGLE}'?|[\[\]{{}},]|:(?=[\s"'\[\]{{}},]|$)"""
    r"""|[^\s\[\]{},"'](?:[^\[\]{},:]|:(?!\s|$))*+"""
)
_INCLUDE_LINE = re.compile(r"""!?include(?:optional|_if_exists)?\s+["']?([^"'\s;=]+)["']?\s*;?$""", re.IGNORECASE)


@dataclass(frozen=True, slots=True)
class Scalar:
    keys: tuple[str, ...]
    value: str
    line: int
    tag: str = ""


class _Flow:
    """Track JSON and YAML flow collections without recursion."""

    def __init__(self, base: tuple[str, ...] = ()) -> None:
        self.base = base
        self.frames: list[tuple[str, list[str]]] = []
        self.pending: tuple[str, int] | None = None

    def feed(self, token: str, line: int) -> Iterator[Scalar]:
        if token in ("{", "["):
            if len(self.frames) >= MAX_DEPTH:
                raise ScanStopError("nesting limit reached")
            self.frames.append((token, []))
            self.pending = None
        elif token in ("}", "]"):
            yield from self._flush()
            if not self.frames or self.frames.pop()[0] != ("{" if token == "}" else "["):
                raise ScanStopError("malformed collection")
        elif token == ",":
            yield from self._flush()
            if self.frames:
                self.frames[-1][1].clear()
        elif token == ":":
            if self.frames and self.pending:
                self.frames[-1][1][:] = [self.pending[0]]
            self.pending = None
        else:
            value = _unquote(token)
            self.pending = None if value is None else (value, line)

    def _flush(self) -> Iterator[Scalar]:
        if self.pending:
            keys = self.base + tuple(key for _, current in self.frames for key in current)
            yield Scalar(keys, *self.pending)
        self.pending = None


def _unquote(token: str) -> str | None:
    if token.startswith('"'):
        try:
            return json.loads(token)
        except ValueError:
            return None
    if token.startswith("'"):
        return token[1:-1].replace("''", "'") if len(token) > 1 and token.endswith("'") else None
    return token.strip()


def json_scalars(text: str) -> Iterator[Scalar]:
    flow = _Flow()
    line, position = 1, 0
    for match in _JSON_TOKEN.finditer(text):
        line += text.count("\n", position, match.start())
        position = match.start()
        if not match[0].startswith("/"):
            yield from flow.feed(match[0], line)
    if flow.frames:
        raise ScanStopError("malformed collection")


def _flow_line(flow: _Flow, content: str, line: int) -> Iterator[Scalar]:
    for match in _FLOW_TOKEN.finditer(content):
        token = match[0]
        if token.startswith("#"):
            return
        commented = token[0] not in "\"'" and " #" in token
        yield from flow.feed(token.partition(" #")[0] if commented else token, line)
        if commented or not flow.frames:
            return


def yaml_scalars(text: str) -> Iterator[Scalar]:
    """Scan the block-style YAML subset used by configuration files, with line numbers."""
    stack: list[tuple[int, str]] = []
    flow: _Flow | None = None
    block: int | None = None
    quote = ""
    for number, raw in enumerate(text.split("\n"), 1):
        content = raw.strip()
        if quote:
            quote = "" if quote in content else quote
            continue
        if flow:
            yield from _flow_line(flow, content, number)
            flow = flow if flow.frames else None
            continue
        if not content:
            continue
        indent = len(raw) - len(raw.lstrip(" "))
        if block is not None:
            if indent > block:
                continue
            block = None
        if raw.startswith(("---", "...")):
            stack.clear()
            continue
        if content.startswith(("#", "%", "{{")):
            continue
        parent, item = indent, False
        for _ in range(MAX_DEPTH):
            if content != "-" and not content.startswith("- "):
                break
            while stack and stack[-1][0] > indent:
                stack.pop()
            parent, item = indent, True
            rest = content[1:].lstrip()
            indent += len(content) - len(rest)
            content = rest
        if not content or content.startswith("#"):
            continue
        key, value = split_key(content)
        if key is not None:
            while stack and stack[-1][0] >= indent:
                stack.pop()
            stack.append((indent, key))
            parent = indent
        elif not item and content[0] not in "[{":
            continue  # Continuation of a multi-line plain scalar.
        tag = ""
        while value.startswith(("!", "&")):
            prefix, _, value = value.partition(" ")
            tag = prefix if prefix.startswith("!") else tag
            value = value.strip()
        if not value or value.startswith(("#", "{{")):
            continue
        keys = tuple(name for _, name in stack)
        if value[0] in "|>":
            block = parent
        elif value[0] in "[{":
            flow = _Flow(keys)
            yield from _flow_line(flow, value, number)
            flow = flow if flow.frames else None
        elif value[0] in "\"'":
            match = _QUOTED.match(value)
            if match and (match["double"] or match["single"]):
                if scalar := _unquote(match[0]):
                    yield Scalar(keys, scalar, number, tag)
            else:
                quote = value[0]
        else:
            yield Scalar(keys, value.partition(" #")[0].strip(), number, tag)
    if flow:
        raise ScanStopError("malformed collection")


def split_key(content: str) -> tuple[str | None, str]:
    if content[0] in "\"'":
        match = _QUOTED.match(content)
        rest = content[match.end() :].lstrip() if match else ""
        if match and (rest == ":" or rest.startswith((": ", ":\t"))):
            return _unquote(match[0]) or "", rest[1:].strip()
        return None, content
    if content[0] in "[{!&*|>":
        return None, content
    end, comment = content.find(": "), content.find(" #")
    if comment >= 0 and (end < 0 or comment < end):
        content, end = content[:comment].rstrip(), -1
    if end >= 0:
        return content[:end].strip(), content[end + 1 :].strip()
    return (content[:-1].strip(), "") if content.endswith(":") else (None, content)


def ini_scalars(text: str, *, toml: bool) -> Iterator[Scalar]:
    section: tuple[str, ...] = ()
    flow: _Flow | None = None
    quote = ""
    for number, raw in enumerate(text.split("\n"), 1):
        content = raw.strip()
        if quote:
            quote = "" if quote in content else quote
            continue
        if flow:
            yield from _flow_line(flow, content, number)
            flow = flow if flow.frames else None
            continue
        if not content or content[0] in "#;":
            continue
        if content[0] == "[":
            section = (content.lstrip("[").partition("]")[0].strip(),)
            continue
        if match := _INCLUDE_LINE.match(content):
            yield Scalar(("include",), match[1], number)
            continue
        separators = [content.find("="), -1 if toml else content.find(":")]
        cut = min((position for position in separators if position > 0), default=0)
        value = content[cut + 1 :].strip()
        if not cut or not value:
            continue
        keys = (*section, content[:cut].strip().strip("\"'"))
        if toml and value.startswith(('"""', "'''")):
            quote = value[:3] if value.count(value[:3]) == 1 else ""
        elif toml and value[0] == "[":
            flow = _Flow(keys)
            yield from _flow_line(flow, value, number)
            flow = flow if flow.frames else None
        elif value[0] in "\"'":
            match = _QUOTED.match(value)
            if match and (scalar := _unquote(match[0])):
                yield Scalar(keys, scalar, number)
        else:
            yield Scalar(keys, value.partition(" #")[0].partition(" ;")[0].strip(), number)
    if flow:
        raise ScanStopError("malformed collection")
