"""Conservative file-local variable expansion without an interpreter or process environment."""

from __future__ import annotations

import re
from collections import Counter

MAX_VALUE = 1024
MAX_BINDINGS = 64
MAX_REPLACEMENTS = 16
HERE = "\x01"
_NAME = r"[A-Za-z_][A-Za-z0-9_]*"
_VAR = re.compile(r"\$(?:\{([\w.-]+)\}|([A-Za-z_]\w*))")
_VALUE = re.compile(r"[a-zA-Z0-9_./\x01-]+")
_DECLARATION = re.compile(rf'(?:(?:export|readonly)\s+)?({_NAME})=("[^"]+"|[^\s;"\']+)(?:;?\s*(?:#.*)?)')
_WRITES = re.compile(rf"(?<![\w$])({_NAME})\+?=")
_MUTATE = re.compile(r"(?:^|[;&|()\s])(?:read|unset|eval|source|declare|typeset|local|for|\.)\s")
_SETUP = re.compile(r"set\s+(?:-[a-zA-Z]+\s*)+(?:pipefail)?")


def substitute(value: str, known: dict[str, str]) -> str | None:
    if len(value) > MAX_VALUE or value.count("$") > MAX_REPLACEMENTS:
        return None
    expanded = _VAR.sub(lambda match: known.get(match[1] or match[2], "$"), value)
    return expanded if len(expanded) <= MAX_VALUE and _VALUE.fullmatch(expanded) else None


def shell_bindings(text: str) -> tuple[dict[str, str], int]:
    # Only a straight-line prologue can establish bindings. Later commands can invalidate them.
    known: dict[str, str] = {}
    writes = Counter(match[1] for match in _WRITES.finditer(text))
    prologue = True
    for line, raw in enumerate(text.split("\n"), 1):
        content = raw.strip()
        if not content or content.startswith("#"):
            continue
        if prologue and _SETUP.fullmatch(content):
            continue
        if prologue and (match := _DECLARATION.fullmatch(content)):
            if len(known) >= MAX_BINDINGS or writes[match[1]] != 1:
                continue
            value = substitute(match[2].strip('"'), known)
            if value and not value.startswith("/"):
                known[match[1]] = value
            continue
        prologue = False
        if _MUTATE.search(content):
            # A dot command may use an established path, but can change all variables for later commands.
            return known, line if content.startswith((". ", "source ")) else line - 1
    return known, text.count("\n") + 1
