"""Runtime roots from the volume mounts of one container. Purely lexical."""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from pathlib import PurePosixPath
from typing import Any

from .runtime_roots import RuntimeRoots

_VOLUME_NAME = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")
_FIELDS = frozenset({"name", "mountPath", "subPath", "readOnly", "recursiveReadOnly", "mountPropagation"})


def runtime_roots_from_mounts(mounts: Iterable[Mapping[str, Any]], *, volumes: Mapping[str, str]) -> dict[str, str]:
    """Return ``runtime_roots`` for the normalized Kubernetes ``volumeMounts`` of one container.

    ``volumes`` maps each volume name to the canonical repository directory that supplies its content.
    The caller is responsible for that claim. The empty string is the repository root.

    The result covers every mount or none. A mount without a known volume, a repeated or nested
    ``mountPath``, a ``subPathExpr``, an unknown field and any noncanonical or templated path raise
    ``ValueError``.
    """
    for name, directory in volumes.items():
        if not isinstance(name, str) or not _VOLUME_NAME.fullmatch(name):
            raise ValueError("volume name must be a literal Kubernetes volume name")
        _check_directory(directory)

    roots: dict[str, str] = {}
    for mount in mounts:
        path, directory = _binding(mount, volumes)
        if path in roots:
            raise ValueError("container mount paths must be unique")
        roots[path] = directory
    RuntimeRoots(roots)
    # An inner mount hides part of the outer volume, so the outer binding would not hold everywhere.
    if any(str(parent) in roots for path in roots for parent in PurePosixPath(path).parents):
        raise ValueError("container mount paths must not be nested")
    return roots


def _binding(mount: object, volumes: Mapping[str, str]) -> tuple[str, str]:
    if not isinstance(mount, Mapping):
        raise ValueError("container mount must be a mapping")
    if "subPathExpr" in mount:
        raise ValueError("container mount must not use subPathExpr")
    if not _FIELDS.issuperset(mount):
        raise ValueError("container mount has an unknown field")
    name, path = mount.get("name"), mount.get("mountPath")
    if not isinstance(name, str) or name not in volumes:
        raise ValueError("container mount must name a known volume")
    # RuntimeRoots also accepts variable tokens as keys. A mount path must be absolute.
    if not isinstance(path, str) or not path.startswith("/"):
        raise ValueError("container mount path must be absolute")
    # Kubernetes treats an empty subPath as the volume root.
    sub_path = mount.get("subPath", "")
    _check_directory(sub_path)
    return path, "/".join(part for part in (volumes[name], sub_path) if part)


def _check_directory(directory: object) -> None:
    # Check each part before joining, so that neither can hide a malformed other part.
    RuntimeRoots({"/": directory})  # type: ignore[dict-item]


__all__ = ["runtime_roots_from_mounts"]
