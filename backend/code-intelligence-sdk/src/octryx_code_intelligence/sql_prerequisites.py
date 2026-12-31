"""Opt-in expansion of prerequisites that SQL files state in their leading line comments.

With the header ``require`` the supported form is ``-- require: sibling.sql``, one file name per comment.
Callers supply all text; no I/O happens here. Error messages never contain supplied data.
"""

from __future__ import annotations

import re
from collections.abc import Mapping

from .resource_paths import canonical_path, join_path, parent_directory

MAX_FILE_PREREQUISITES = 1_000

_HEADER = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,62}")
_LEADING_LINE = re.compile(r"[ \t\f\v]*(?:--([^\r\n]*))?(?:\r\n|\r|\n|\Z)")
_BLOCK = re.compile(r"[ \t\f\v]*/\*")
_COMMENT_EDGE = re.compile(r"/\*|\*/")
_VALUE = re.compile(r"[ \t]*(\w[\w.-]*\.[sS][qQ][lL])[ \t]*")


def expand_prerequisites(
    header: str, baseline: tuple[str, ...], migrations: tuple[str, ...], files: Mapping[str, str], *, max_added: int
) -> tuple[str, ...]:
    """Return ``migrations`` with each stated prerequisite placed before the first file that needs it.

    Baseline files already run first, so they satisfy a prerequisite and their own headers are not read.
    The declared order never changes. A prerequisite that is declared later raises ``ValueError``, as do
    malformed, repeated, missing and cyclic ones and more than ``max_added`` additional files.
    """
    if not _HEADER.fullmatch(header):
        raise ValueError("SQL prerequisite header must be a simple ASCII identifier")
    declared, done = frozenset(migrations), set(baseline)
    order: list[str] = []
    added = 0
    for migration in migrations:
        active = {migration}
        stack = [(migration, iter(_prerequisites(header, migration, files)))]
        while stack:
            path, pending = stack[-1]
            required = next(pending, None)
            if required is None:
                stack.pop()
                active.remove(path)
                done.add(path)
                order.append(path)
            elif required in active:
                raise ValueError("SQL prerequisites form a cycle")
            elif required in declared and required not in done:
                raise ValueError("SQL prerequisite contradicts the declared order")
            elif required not in done:
                added += 1
                if added > max_added:
                    raise ValueError("SQL plan has too many paths")
                active.add(required)
                stack.append((required, iter(_prerequisites(header, required, files))))
    return tuple(order)


def _prerequisites(header: str, path: str, files: Mapping[str, str]) -> tuple[str, ...]:
    """Read leading line directives, skipping whitespace and opaque block comments."""
    text = files.get(path)
    if not isinstance(text, str):
        raise ValueError("SQL prerequisite is missing or not text")
    directive = re.compile(rf"[ \t]*{header}[ \t]*:")
    supported = re.compile(rf"[ \t]+{header}:")
    directory = parent_directory(path)
    result: dict[str, None] = {}
    position = 1 if text.startswith("\ufeff") else 0
    while position < len(text):
        if start := _BLOCK.match(text, position):
            depth = 1
            for edge in _COMMENT_EDGE.finditer(text, start.end()):
                depth += 1 if edge[0] == "/*" else -1
                if not depth:
                    position = edge.end()
                    break
            else:
                raise ValueError("unterminated SQL header comment")
            continue
        if not (line := _LEADING_LINE.match(text, position)):
            break
        position = line.end()
        comment = line[1]
        if comment is None or not directive.match(comment):
            continue
        prefix = supported.match(comment)
        value = _VALUE.fullmatch(comment, prefix.end()) if prefix else None
        required = join_path(directory, value[1]) if value else None
        if required is None or canonical_path(required) != required:
            raise ValueError("malformed SQL prerequisite")
        if required in result:
            raise ValueError("duplicate SQL prerequisite in one file")
        if len(result) >= MAX_FILE_PREREQUISITES:
            raise ValueError("SQL file has too many prerequisites")
        result[required] = None
    return tuple(result)


__all__ = ["MAX_FILE_PREREQUISITES", "expand_prerequisites"]
