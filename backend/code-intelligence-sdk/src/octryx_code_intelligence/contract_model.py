"""HTTP contract evidence and the exact path form both sides are compared in."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass

__all__ = ["METHODS", "Evidence", "Extraction", "normalize_route", "url_route"]

METHODS = frozenset({"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"})
MAX_ROUTE_CHARS = 2048

_HOLE = "\x00"
_LITERAL = re.compile(r"[A-Za-z0-9._~%@,=&-]+")
# A converter that can span segments, such as ``path``, has no single-segment equivalent.
_PARAMETER = re.compile(r"\{(?:[A-Za-z_]\w*(?::(?:str|int|float|uuid))?)?\}|:[A-Za-z_]\w*", re.ASCII)
_ORIGIN = re.compile(r"https?://([^/?#\s]+)", re.IGNORECASE)
_HOST = re.compile(r"[A-Za-z0-9.-]+(?::[0-9]+)?|\[[0-9A-Fa-f:.]+\](?::[0-9]+)?")


@dataclass(frozen=True, slots=True)
class Evidence:
    """One HTTP call or route read from source.

    ``complete`` is false when a base URL, mount or prefix outside the literal can change the path.
    Providers name their handler. Consumers belong to the declaration around ``line``.
    """

    side: str
    method: str
    route: str
    line: int
    complete: bool
    handler: str | None = None
    handler_line: int | None = None


@dataclass(frozen=True, slots=True)
class Extraction:
    evidence: tuple[Evidence, ...] = ()
    unresolved: int = 0


def _segments(path: str) -> list[str] | None:
    if len(path) > MAX_ROUTE_CHARS or not path.startswith("/"):
        return None
    parts = path[1:].split("/")
    # Only the last part may be empty: a trailing slash is a different path.
    if any(part in ("", ".", "..") for part in parts[:-1]) or parts[-1] in (".", ".."):
        return None
    return parts


def _join(parts: Sequence[str], parameter: re.Pattern[str]) -> str | None:
    result = []
    for part in parts:
        if parameter.fullmatch(part):
            result.append("{}")
        elif not part or _LITERAL.fullmatch(part):
            result.append(part)
        else:
            return None
    return "/" + "/".join(result)


def normalize_route(route: object) -> str | None:
    """Replace whole-segment parameters by ``{}``. Return None for unsupported patterns."""
    if not isinstance(route, str):
        return None
    parts = _segments(route)
    return None if parts is None else _join(parts, _PARAMETER)


def url_route(parts: Sequence[str | None], *, root_relative: bool) -> tuple[str, bool] | None:
    """Return the path of a URL and whether it is complete. A None part is an interpolated value.

    ``root_relative`` says that the client sends ``/path`` unchanged, without an own base URL.
    """
    if any(part is not None and _HOLE in part for part in parts):
        return None
    text = re.split(r"[?#]", "".join(_HOLE if part is None else part for part in parts), maxsplit=1)[0]
    if origin := _ORIGIN.match(text):
        complete = _HOST.fullmatch(origin[1]) is not None
        if not complete and _HOLE not in origin[1]:
            return None
        path = text[origin.end() :] or "/"
    elif text.startswith(_HOLE + "/"):
        complete, path = False, text[1:]
    else:
        complete, path = root_relative, text
    segments = _segments(path)
    route = None if segments is None else _join(segments, re.compile(_HOLE))
    return None if route is None else (route, complete)
