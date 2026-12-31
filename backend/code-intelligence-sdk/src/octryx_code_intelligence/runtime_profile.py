"""Named runtime bindings of one environment. Purely lexical: profiles are never merged with each other."""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import PurePosixPath
from types import MappingProxyType
from typing import Any

from .deployment_mounts import runtime_roots_from_mounts
from .runtime_roots import RuntimeRoots

# Applies separately to the roots, the mounts and the volumes of one profile.
MAX_BINDINGS = 256
MAX_MOUNT_FIELDS = 8

_NAME = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,63}")
_OPTIONS: Mapping[str, tuple[str | bool, ...]] = MappingProxyType(
    {
        "readOnly": (False, True),
        "recursiveReadOnly": ("Disabled", "IfPossible", "Enabled"),
        "mountPropagation": ("None", "HostToContainer", "Bidirectional"),
    }
)


@dataclass(frozen=True, slots=True)
class RuntimeProfile:
    """The bindings of one environment. Any malformed entry raises ``ValueError`` instead of being ignored.

    ``roots`` binds absolute prefixes or ``${NAME}`` tokens to canonical repository directories.
    ``mounts`` and ``volumes`` have the meaning and validation of ``runtime_roots_from_mounts``.
    Absolute prefixes must not repeat or contain each other, whether they come from roots or mounts.
    All inputs are copied and the stored mappings are read-only.
    """

    name: str
    roots: Mapping[str, str]
    mounts: tuple[Mapping[str, Any], ...] = ()
    volumes: Mapping[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not _NAME.fullmatch(self.name):
            raise ValueError("runtime profile name must be a simple ASCII identifier")
        if not isinstance(self.mounts, tuple):
            raise ValueError("runtime profile mounts must be a tuple")
        if len(self.mounts) > MAX_BINDINGS:
            raise ValueError("runtime profile has too many mounts")
        object.__setattr__(self, "roots", _read_only(self.roots, MAX_BINDINGS))
        object.__setattr__(self, "volumes", _read_only(self.volumes, MAX_BINDINGS))
        object.__setattr__(self, "mounts", tuple(map(_read_only_mount, self.mounts)))
        self.bindings()

    def __reduce__(self):
        # Read-only mapping views cannot be pickled or deep-copied.
        return RuntimeProfile, (self.name, dict(self.roots), tuple(map(dict, self.mounts)), dict(self.volumes))

    def bindings(self) -> dict[str, str]:
        """Return a new ``runtime_roots`` mapping for this environment only."""
        mounted = runtime_roots_from_mounts(self.mounts, volumes=self.volumes)
        if not mounted.keys().isdisjoint(self.roots):
            raise ValueError("runtime profile binds an absolute prefix more than once")
        combined = {**self.roots, **mounted}
        RuntimeRoots(combined)
        absolute = [PurePosixPath(key) for key in combined if key.startswith("/")]
        if any(str(parent) in combined for path in absolute for parent in path.parents):
            raise ValueError("runtime profile absolute prefixes must not overlap")
        return combined


def _read_only(value: object, limit: int) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise ValueError("runtime profile entry must be a mapping")
    copied: dict[str, Any] = {}
    for key, item in value.items():
        if len(copied) >= limit:
            raise ValueError("runtime profile mapping has too many entries")
        # Only immutable scalars are kept, so a shallow copy is a complete copy.
        if not isinstance(key, str) or not isinstance(item, (str, bool)):
            raise ValueError("runtime profile mapping has an invalid key or value")
        if key in copied:
            raise ValueError("runtime profile mapping repeats a key")
        copied[key] = item
    return MappingProxyType(copied)


def _read_only_mount(value: object) -> Mapping[str, Any]:
    mount = _read_only(value, MAX_MOUNT_FIELDS)
    if any(name in mount and mount[name] not in allowed for name, allowed in _OPTIONS.items()):
        raise ValueError("runtime profile mount has an invalid option")
    return mount


__all__ = ["MAX_BINDINGS", "RuntimeProfile"]
