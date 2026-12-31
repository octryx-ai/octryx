"""Explicit bindings from runtime directories to repository directories. Purely lexical."""

from __future__ import annotations

import re
from collections.abc import Mapping

from .resource_paths import MAX_VALUE_CHARS, canonical_path, is_local

_MOUNT = re.compile(r"/|(?:/[\w.-]+)+")
_TOKEN = re.compile(r"\$\{[A-Za-z_][\w.-]*\}")
_SHORT_VARIABLE = re.compile(r"\$([A-Za-z_]\w*)")


class RuntimeRoots:
    """Validated bindings. Any malformed entry raises ``ValueError`` instead of being ignored.

    A key is an absolute mount prefix such as ``/opt/app`` or a variable token such as ``${APP_DIR}``.
    A value is a canonical repository directory. The empty string is the repository root.
    """

    def __init__(self, bindings: Mapping[str, str] | None = None) -> None:
        self._directories: dict[tuple[str, ...], str] = {}
        for key, directory in (bindings or {}).items():
            if not _valid_key(key):
                raise ValueError("runtime root must be a canonical absolute path or a ${NAME} token")
            if not _valid_directory(directory):
                raise ValueError("runtime root target must be a canonical repository directory")
            self._directories[_segments(key)] = directory

        self._depth = max(map(len, self._directories), default=0)

    def locate(self, value: str) -> str | None:
        """Return the repository path under the longest bound prefix, or ``None`` without a binding.

        The path is not checked for existence. A caller must not try other rules when it is missing.
        """
        if not value or not self._directories or ".." in value.split("/"):
            return None
        parts = _segments(value)
        for size in range(min(self._depth, len(parts)), 0, -1):
            directory = self._directories.get(parts[:size])
            if directory is not None:
                return "/".join(part for part in (directory, *parts[size:]) if part)
        return None

    def permits(self, name: str, value: str) -> bool:
        """Return whether a file may define variable ``name`` as ``value`` without contradicting its binding."""
        directory = self._directories.get((f"${{{name}}}",))
        return directory is None or self.locate(value) == directory


def _segments(value: str) -> tuple[str, ...]:
    # The first segment is empty for an absolute path, so "/" is a prefix of absolute paths only.
    first, *rest = value.split("/")
    if match := _SHORT_VARIABLE.fullmatch(first):
        first = f"${{{match[1]}}}"
    return (first, *(part for part in rest if part not in ("", ".")))


def _valid_key(key: object) -> bool:
    if not isinstance(key, str) or len(key) > MAX_VALUE_CHARS:
        return False
    if _TOKEN.fullmatch(key):
        return True
    return bool(_MOUNT.fullmatch(key)) and not {".", ".."} & set(key.split("/"))


def _valid_directory(directory: object) -> bool:
    if not isinstance(directory, str):
        return False
    return not directory or (is_local(directory) and canonical_path(directory) == directory)


__all__ = ["RuntimeRoots"]
