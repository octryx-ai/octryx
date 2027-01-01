"""Commit prefixes pinned in YAML manifests, and their conservative resolution to known commits.

A pin is a lead, not a dependency read from source. It resolves only when its prefix names exactly one known commit
of one repository. Results hold commit prefixes, component keys and lines, never other manifest values.
"""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Literal

from .git_objects import COMMIT_ID
from .resource_scalars import Scalar, yaml_scalars
from .template_fields import ScanStopError

__all__ = ["MANIFEST_SUFFIXES", "MAX_PINS", "CommitIndex", "CommitMatch", "RevisionPin", "revision_pins"]

MANIFEST_SUFFIXES = (".yaml", ".yml")
MAX_PINS = 200
_MAX_VALUE = 500
_HEAD = 7

# ``commit.<component>`` for any component name.
_COMPONENT = re.compile(r"commit\.([A-Za-z0-9][A-Za-z0-9._/-]{0,127})")
# ``<timestamp>-<commit>`` with an optional ``-<suffix>``.
_RELEASE_TAG = re.compile(
    r"[0-9]{8,14}(?:[T._-]?[0-9]{4,6}Z?)?-(?P<commit>[0-9a-f]{7,64})(?:-[A-Za-z0-9][A-Za-z0-9._-]*)?"
)
_BARE_COMMIT = re.compile(r"[0-9a-f]{7,64}")
# Most manifests hold no pin, so they are never scanned.
_HINT = re.compile(r"[0-9Z]-[0-9a-f]{7}|commit\.")


@dataclass(frozen=True, slots=True)
class RevisionPin:
    prefix: str
    line: int
    component: str | None = None


def revision_pins(text: str, *, limit: int = MAX_PINS) -> tuple[list[RevisionPin], bool]:
    """Return the distinct pins of one YAML manifest, and whether it was scanned completely.

    A release tag counts under any key, also as the tag of an image. A bare commit id counts only below a
    ``commit.<component>`` key, or as the ``value`` that follows a ``name`` of that form.
    """
    if not _HINT.search(text):
        return [], True
    found: dict[tuple[str, str | None], RevisionPin] = {}
    label: Scalar | None = None
    try:
        for scalar in yaml_scalars(text):
            component = _component(scalar, label)
            label = scalar if scalar.keys and scalar.keys[-1] in ("name", "key") else None
            prefix = _commit_prefix(scalar.value, component)
            if prefix is None or (prefix, component) in found:
                continue
            if len(found) >= limit:
                return list(found.values()), False
            found[prefix, component] = RevisionPin(prefix, scalar.line, component)
    except ScanStopError:
        return list(found.values()), False
    return list(found.values()), True


def _component(scalar: Scalar, label: Scalar | None) -> str | None:
    if not scalar.keys:
        return None
    names = [scalar.keys[-1]]
    if scalar.keys[-1] == "value":
        names = list(scalar.keys[-2:-1])
        if label is not None and label.keys[:-1] == scalar.keys[:-1]:
            names.append(label.value)
    return next((match[1] for name in names if (match := _COMPONENT.fullmatch(name))), None)


def _commit_prefix(value: str, component: str | None) -> str | None:
    if len(value) > _MAX_VALUE:
        return None
    # An image reference ends in ``:<tag>`` and may add ``@<digest>``.
    if match := _RELEASE_TAG.fullmatch(value.partition("@")[0].rpartition(":")[2]):
        commit = match["commit"]
        # Only digits are more likely a build number, unless the key says that this is a commit.
        return commit if component or not commit.isdigit() else None
    return value if component and _BARE_COMMIT.fullmatch(value) and not value.isdigit() else None


@dataclass(frozen=True, slots=True)
class CommitMatch:
    repository: str
    commit: str
    # The path and content digest of each file whose history names the commit.
    files: dict[str, str] = field(default_factory=dict)


class CommitIndex:
    """Match a fixed set of prefixes against commits, keeping only the commits that some prefix names."""

    def __init__(self, prefixes: Iterable[str]) -> None:
        self._matches: dict[str, dict[tuple[str, str], CommitMatch]] = {}
        self._by_head: dict[str, list[str]] = defaultdict(list)
        for prefix in dict.fromkeys(prefixes):
            if not _BARE_COMMIT.fullmatch(prefix):
                raise ValueError("a commit prefix needs 7 to 64 lowercase hexadecimal characters")
            self._matches[prefix] = {}
            self._by_head[prefix[:_HEAD]].append(prefix)

    def add(self, repository: str, commit: str, path: str | None = None, digest: str = "") -> None:
        if not COMMIT_ID.fullmatch(commit):
            raise ValueError("commit must be a full commit id")
        for prefix in self._by_head.get(commit[:_HEAD], ()):
            if commit.startswith(prefix):
                match = self._matches[prefix].setdefault((repository, commit), CommitMatch(repository, commit))
                if path is not None:
                    match.files[path] = digest

    def resolve(self, prefix: str) -> tuple[Literal["unique", "ambiguous", "unknown"], CommitMatch | None]:
        """Two commits, or one commit known in two repositories, are ambiguous and never resolve to either."""
        matches = list(self._matches.get(prefix, {}).values())
        if len(matches) == 1:
            return "unique", matches[0]
        return ("ambiguous" if matches else "unknown"), None
