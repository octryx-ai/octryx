"""Count the values of a configuration file that must stay hidden. Only the count leaves this module.

JSON, TOML and XML are parsed strictly. YAML, INI and properties files use the bounded line scanners, so block
scalars, templated values and empty values are not counted there. Anything unreadable has no count.
"""

from __future__ import annotations

import json
import tomllib
from collections.abc import Callable
from typing import Any
from xml.parsers import expat

from .resource_paths import canonical_path, file_name
from .resource_scalars import ini_scalars, yaml_scalars
from .resources import MAX_FILE_CHARS
from .template_fields import ScanStopError

MAX_COUNT = MAX_FILE_CHARS


def structure_count(path: object, data: object) -> int | None:
    """Return the number of configured values, or None when the file is unsupported, malformed or has none."""
    if not isinstance(path, str) or canonical_path(path) != path or not isinstance(data, bytes):
        return None
    _, dot, suffix = file_name(path).rpartition(".")
    counter = _COUNTERS.get(suffix.lower()) if dot else None
    if counter is None or len(data) > MAX_FILE_CHARS:
        return None
    try:
        count = counter(data.decode("utf-8-sig"))
    except (ValueError, RecursionError, ScanStopError, expat.ExpatError):
        return None  # Parser errors can quote the input, so none is reported.
    return count if 0 < count <= MAX_COUNT else None


def _leaves(root: Any) -> int:
    pending, count = [root], 0
    while pending:
        item = pending.pop()
        if isinstance(item, dict):
            pending.extend(item.values())
        elif isinstance(item, list):
            pending.extend(item)
        else:
            count += 1
    return count


def _json(text: str) -> int:
    # Objects become lists of their values, so repeated keys are all counted.
    root = json.loads(
        text, object_pairs_hook=lambda pairs: [value for _, value in pairs], parse_int=str, parse_float=str
    )
    return _leaves(root) if isinstance(root, list) else 0


def _toml(text: str) -> int:
    return _leaves(tomllib.loads(text))


def _yaml(text: str) -> int:
    return sum(1 for _ in yaml_scalars(text))


def _ini(text: str) -> int:
    return sum(1 for _ in ini_scalars(text, toml=False))


def _xml(text: str) -> int:
    parser = expat.ParserCreate("utf-8")
    count = 0
    has_text: list[bool] = []

    def start(_tag: str, attributes: dict[str, str]) -> None:
        nonlocal count
        count += len(attributes)
        has_text.append(False)

    def end(_tag: str) -> None:
        has_text.pop()

    def characters(value: str) -> None:
        nonlocal count
        if has_text and not has_text[-1] and value.strip():
            has_text[-1] = True
            count += 1

    def entity(*_declaration: object) -> None:
        raise ScanStopError("XML entities are not supported")

    parser.StartElementHandler = start
    parser.EndElementHandler = end
    parser.CharacterDataHandler = characters
    parser.EntityDeclHandler = entity
    parser.Parse(text.encode("utf-8"), True)
    return count


_COUNTERS: dict[str, Callable[[str], int]] = {
    "json": _json,
    "toml": _toml,
    "yaml": _yaml,
    "yml": _yaml,
    "ini": _ini,
    "cfg": _ini,
    "properties": _ini,
    "xml": _xml,
}

__all__ = ["MAX_COUNT", "structure_count"]
