"""Decide which stored work item an issue reference names, without network access.

Hosts query their items by ``lookup_keys`` and keep those that ``matches_source`` accepts. More than one accepted
item is ambiguous, and the host must then use none. Anything unknown or contradictory is refused.

Another tracker is added by building a resolver with one more system::

    resolver = SourceResolver((*BUILT_IN, KeyTracker("desk", frozenset({"desk"}), re.compile("DESK[0-9]+"))))
"""

from __future__ import annotations

import re
from collections.abc import Iterable

from .source_locations import Repository, remote_location
from .source_trackers import BUILT_IN, GITHUB, PUBLIC_HOSTS, KeyTracker, NumberTracker, SourceRecord, SourceSystem

__all__ = [
    "BUILT_IN", "KeyTracker", "NumberTracker", "Repository", "SourceRecord", "SourceResolver", "SourceSystem",
    "github_target", "lookup_keys", "matches_source", "scoped_keys", "selected_github_target",
]  # fmt: skip

_GITHUB_PATH = re.compile(r"/(?P<owner>[A-Za-z0-9][A-Za-z0-9_-]{0,38})/(?P<repo>[A-Za-z0-9._-]{1,100})")


class SourceResolver:
    """Asks each system in turn. Systems are independent, so a new one cannot change what another accepts."""

    def __init__(self, systems: Iterable[SourceSystem] = BUILT_IN) -> None:
        self.systems = tuple(systems)
        if len({system.name for system in self.systems}) != len(self.systems):
            raise ValueError("source systems must have distinct names")

    def lookup_keys(self, reference: str) -> tuple[str, ...]:
        if not isinstance(reference, str):
            return ()
        return tuple(dict.fromkeys(key for system in self.systems for key in system.lookup_keys(reference)))

    def matches(self, reference: str, repository: Repository, record: SourceRecord) -> bool:
        if not isinstance(reference, str) or not record.key or not record.type:
            return False
        return any(system.matches(reference, repository, record) for system in self.systems)


_DEFAULT = SourceResolver()


def lookup_keys(reference: str) -> tuple[str, ...]:
    """Return the source keys to query for a reference, the reference itself first, or nothing if it is unusable."""
    return _DEFAULT.lookup_keys(reference)


def matches_source(
    reference: str,
    *,
    remote_url: str,
    provider: str,
    source_key: str,
    source_type: str,
    source_instance: str,
    source_project_key: str,
    source_url: str,
) -> bool:
    """Whether the stored item is the one that ``reference`` names in the repository at ``remote_url``.

    The repository completes ``#123`` and ``owner/repo#123``. A URL is complete and may name another repository.
    """
    record = SourceRecord(
        _text(source_key), _text(source_type).lower(), _text(source_instance), _text(source_project_key),
        _text(source_url),
    )  # fmt: skip
    return _DEFAULT.matches(reference, _repository(remote_url, provider), record)


def github_target(reference: str, *, remote_url: str, provider: str) -> tuple[str, str, int] | None:
    """Return owner, name and number of a github.com issue in this repository, spelled as in its remote."""
    repository = _repository(remote_url, provider)
    location = repository.location
    if not isinstance(reference, str) or location is None or location.authority != "github.com":
        return None
    target, home = GITHUB.target(reference, repository), GITHUB.target("#1", repository)
    path = _GITHUB_PATH.fullmatch(location.path)
    if target is None or home is None or path is None or target[:2] != home[:2]:
        return None
    return path["owner"], path["repo"], int(target.id)


def _repository(remote_url: object, provider: object) -> Repository:
    location = remote_location(remote_url)
    kind = _text(provider).lower()
    if kind == "knowledge_snapshot" and location:
        kind = PUBLIC_HOSTS.get(location.authority, kind)
    return Repository(kind, location)


def _text(value: object) -> str:
    # Hosts store unknown values as NULL.
    return value.strip() if isinstance(value, str) else ""

def scoped_keys(reference: str, *, remote_url: str, provider: str) -> tuple[str, ...]:
    """Include qualified storage keys for a number written relative to a known repository."""
    keys = dict.fromkeys(lookup_keys(reference))
    repo = _repository(remote_url, provider)
    if reference.startswith("#"):
        for system in BUILT_IN:
            if isinstance(system, NumberTracker) and (target := system.target(reference, repo)) and target.project:
                keys[f"{target.project}#{target.id}"] = None
    return tuple(keys)


def selected_github_target(reference: str, *, remote_url: str, provider: str,
                           selected: Iterable[tuple[str, str]]) -> tuple[str, str, int] | None:
    """An explicit cross-repository issue must also name a selected repository on the correct host."""
    repo = _repository(remote_url, provider)
    if not reference.startswith("https://github.com/") and (
        repo.provider != "github" or not repo.location or repo.location.authority != "github.com"
    ):
        return None
    if "/" not in reference:
        return None
    targets = {github_target(reference, remote_url=url, provider=kind) for url, kind in selected} - {None}
    canonical = {(owner.lower(), name.lower(), number) for owner, name, number in targets}
    return canonical.pop() if len(canonical) == 1 else None
