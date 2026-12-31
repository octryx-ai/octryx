"""Which patterns people may store, and their form for the linear-time engine (RE2)."""

from __future__ import annotations

import re
from typing import Any

import re2

try:  # Python 3.11+
    from re import _constants as _sre
    from re import _parser as _parse
except ImportError:  # pragma: no cover - older interpreters
    import sre_constants as _sre  # type: ignore[no-redef]
    import sre_parse as _parse  # type: ignore[no-redef]

MAX_PATTERN_CHARS = 300

_REPEATS = {_sre.MAX_REPEAT, _sre.MIN_REPEAT, *([_sre.POSSESSIVE_REPEAT] if hasattr(_sre, "POSSESSIVE_REPEAT") else [])}
_SINGLE = {_sre.LITERAL, _sre.NOT_LITERAL, _sre.IN, _sre.ANY, _sre.CATEGORY}

# Python's Unicode class shorthands as RE2 class bodies (``str.isspace``: \t-\r, \x1c-\x1f, \x85, Z*).
_WORD = r"\p{L}\p{N}_"
_DIGIT = r"\p{Nd}"
_SPACE = r"\t-\r\x1c-\x1f\x85\p{Z}"
_OUTSIDE = {
    "w": f"[{_WORD}]", "W": f"[^{_WORD}]", "d": _DIGIT, "D": r"\P{Nd}",
    "s": f"[{_SPACE}]", "S": f"[^{_SPACE}]", "Z": r"\z",
}
_INSIDE = {"w": _WORD, "d": _DIGIT, "D": r"\P{Nd}", "s": _SPACE}


class UnsafePatternError(ValueError):
    pass


class UnsupportedPatternError(ValueError):
    pass


def _options() -> re2.Options:
    options = re2.Options()
    options.log_errors = False
    return options


_RE2_OPTIONS = _options()


def _children(op, av) -> list:
    if op in _REPEATS:
        return [av[2]]
    if op == _sre.SUBPATTERN:
        return [av[-1]]
    if op == _sre.BRANCH:
        return list(av[1])
    if op in (_sre.ASSERT, _sre.ASSERT_NOT):
        return [av[1]]
    if op == getattr(_sre, "ATOMIC_GROUP", None):
        return [av]
    if op == _sre.GROUPREF_EXISTS:
        return [item for item in av[1:] if item is not None]
    return []


def _repeats_inside(items) -> bool:
    for op, av in items:
        if op in _REPEATS and av[1] > 1:
            return True
        if any(_repeats_inside(child) for child in _children(op, av)):
            return True
    return False


def _has_mandatory_single(items) -> bool:
    # A plain group is matched once per iteration, so a single character inside it is mandatory too.
    return any(op in _SINGLE or (op == _sre.SUBPATTERN and _has_mandatory_single(av[-1])) for op, av in items)


def _check(items) -> None:
    for op, av in items:
        if op in _REPEATS and av[1] > 1:
            body = av[2]
            if _repeats_inside(body) and not _has_mandatory_single(body):
                raise UnsafePatternError()
        for child in _children(op, av):
            _check(child)


def to_re2(pattern: str) -> str:
    out: list[str] = []
    index, in_class = 0, False
    while index < len(pattern):
        char = pattern[index]
        if char == "\\" and index + 1 < len(pattern):
            letter = pattern[index + 1]
            table = _INSIDE if in_class else _OUTSIDE
            if letter in table:
                out.append(table[letter])
            elif in_class and letter in "WSZ":
                raise UnsupportedPatternError()
            else:
                out.append(pattern[index:index + 2])
            index += 2
            continue
        if not in_class and char == "[":
            in_class = True
            out.append(char)
            index += 1
            # A ``]`` right after ``[`` or ``[^`` is a literal member, not the end of the class.
            if pattern.startswith("^", index):
                out.append("^")
                index += 1
            if pattern.startswith("]", index):
                out.append("]")
                index += 1
            continue
        if in_class and char == "]":
            in_class = False
        out.append(char)
        index += 1
    return "".join(out)


def compile_checked(pattern: str) -> Any:
    # The RE2 expression of a pattern that is short enough, compiles in Python and has no unbounded nested repeat.

    if len(pattern) > MAX_PATTERN_CHARS:
        raise UnsafePatternError()
    re.compile(pattern)
    _check(_parse.parse(pattern))
    try:
        return re2.compile(to_re2(pattern), _RE2_OPTIONS)
    except re2.error:
        raise UnsupportedPatternError() from None


__all__ = [
    "MAX_PATTERN_CHARS",
    "UnsafePatternError",
    "UnsupportedPatternError",
    "compile_checked",
    "to_re2",
]
