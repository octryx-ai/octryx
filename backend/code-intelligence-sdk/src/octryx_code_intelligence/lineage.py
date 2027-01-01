"""First-parent lineage rows for files, computed from commit metadata the caller already read.

Pure: no repository, network or filesystem access. Rows are historical leads, never graph evidence.
They hold commit ids, dates, issue references and fixed check codes; content is only classified.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Collection, Iterable, Mapping
from typing import Any, NamedTuple

from .history import MAX_REFERENCES
from .revision_evidence import revision_pins

__all__ = [
    "BASIS",
    "CHECK_CODES",
    "MAX_CONTENT_BYTES",
    "MAX_FILE_ROWS",
    "MAX_ROWS",
    "HistoricalChange",
    "HistoricalCommit",
    "LineageSelection",
    "blob_id",
    "check_codes",
    "first_parent_chain",
    "historical_pins",
    "lineage_references",
    "lineage_row",
    "needs_content",
]

BASIS = "first_parent"
CHECK_CODES = ("sql_index", "sql_migration", "deployment_pin", "configuration")
MAX_FILE_ROWS = 32
MAX_ROWS = 10_000
MAX_CONTENT_BYTES = 1_000_000

_SQL = (".sql", ".ddl")
_YAML = (".yaml", ".yml")
_CONFIGURATION = (*_YAML, ".toml", ".ini", ".cfg", ".conf", ".properties", ".env")
_MIGRATION_FOLDERS = frozenset({"migration", "migrations", "flyway", "liquibase", "changelog", "changelogs"})
_MIGRATION_NAME = re.compile(r"(?:[vu]\d[\w.]*__|r__|\d{3,}[_-])")

# An unterminated comment or string runs to the end, which keeps the scan linear.
_SQL_NOISE = re.compile(r"--[^\n]*|/\*.*?(?:\*/|\Z)|'[^']*(?:'|\Z)", re.S)
_SQL_INDEX = re.compile(
    r"\b(?:CREATE\s+(?:(?:UNIQUE|BITMAP|CLUSTERED|NONCLUSTERED)\s+)*INDEX|(?:ALTER|DROP)\s+INDEX|REINDEX)\b", re.I
)
_SQL_TABLE_CHANGE = re.compile(r"\b(?:ALTER|DROP)\s+TABLE\b", re.I)

_TAG = r"(?::[\w.-]+|@sha256:[0-9a-f]{64})"
_DOCKER_PIN = re.compile(rf"^[ \t]*FROM[ \t]+(?:--platform=\S+[ \t]+)?\S+{_TAG}(?=\s|$)", re.I | re.M)
_IMAGE_PIN = re.compile(rf"^[ \t-]*image[ \t]*:[ \t]*[\"']?[^\s\"'#]+{_TAG}[\"']?[ \t\r]*(?:#.*)?$", re.M)
_REVISION_PIN = re.compile(r"^[ \t-]*targetRevision[ \t]*:[ \t]*[\"']?(?:v?\d|[0-9a-f]{40})", re.M)
_TAG_VALUE = re.compile(r"^[ \t-]*(?:tag|digest|imageTag|newTag)[ \t]*:[ \t]*[\"']?\w", re.M)
_IMAGE_CONTEXT = re.compile(r"^[ \t-]*(?:image|images|repository)[ \t]*:", re.M)
_CHART_VERSION = re.compile(r"^[ \t-]*(?:version|appVersion)[ \t]*:[ \t]*[\"']?\w", re.M)


class HistoricalCommit(NamedTuple):
    id: str
    parents: tuple[str, ...]
    date: str
    references: tuple[str, ...]


class HistoricalChange(NamedTuple):
    """One file that differs between a commit and its first parent. ``blob`` is None when unknown."""

    commit: HistoricalCommit
    path: str
    blob: str | None
    deleted: bool = False


def first_parent_chain(
    commits: Mapping[str, HistoricalCommit], head: str, limit: int
) -> tuple[list[HistoricalCommit], bool]:
    """Return up to ``limit`` commits from ``head`` along first parents, and whether a root was reached."""
    chain: list[HistoricalCommit] = []
    seen: set[str] = set()
    current = commits.get(head)
    while current is not None and len(chain) < limit:
        if current.id in seen:
            raise ValueError("cyclic commit parents")
        seen.add(current.id)
        chain.append(current)
        if not current.parents:
            return chain, True
        current = commits.get(current.parents[0])
    return chain, False


def lineage_references(commit: HistoricalCommit, commits: Mapping[str, HistoricalCommit]) -> list[str]:
    """Return the references of ``commit``, then those of the parents it merged, as far as they were read."""
    found = dict.fromkeys(commit.references)
    for parent in commit.parents[1:]:
        if parent in commits:
            found.update(dict.fromkeys(commits[parent].references))
    return list(found)[:MAX_REFERENCES]


class LineageSelection:
    """The newest changes of the allowed files. Changes must be added newest first."""

    def __init__(self, allowed: Collection[str]) -> None:
        self._allowed = frozenset(allowed)
        self._total = 0
        self.limited = False
        self.changes: dict[str, list[HistoricalChange]] = {}

    def add(self, changes: Iterable[HistoricalChange]) -> None:
        for change in changes:
            if change.path not in self._allowed:
                continue
            rows = self.changes.get(change.path, [])
            if any(row.commit.id == change.commit.id for row in rows):
                continue
            if len(rows) >= MAX_FILE_ROWS or self._total >= MAX_ROWS:
                self.limited = True
                continue
            self.changes.setdefault(change.path, rows).append(change)
            self._total += 1


def lineage_row(
    change: HistoricalChange, references: Iterable[str], *, same_content: bool, checks: Iterable[str]
) -> dict[str, Any]:
    return {
        "commit": change.commit.id,
        "references": list(references),
        "basis": BASIS,
        "date": change.commit.date,
        "same_content": same_content and not change.deleted,
        "checks": list(checks),
    }


def blob_id(data: bytes) -> str:
    """Return the SHA-1 git object id of a file with these bytes."""
    return hashlib.sha1(b"blob %d\0" % len(data) + data, usedforsecurity=False).hexdigest()


def _name(path: str) -> str:
    return path.rsplit("/", 1)[-1].lower()


def _is_dockerfile(name: str) -> bool:
    return name in ("dockerfile", "containerfile") or name.startswith("dockerfile.") or name.endswith(".dockerfile")


def needs_content(path: str) -> bool:
    """Whether ``check_codes`` can say more about this file when it gets the content."""
    name = _name(path)
    return name.endswith((*_SQL, *_YAML)) or name == "chart.lock" or _is_dockerfile(name)


def check_codes(path: str, content: bytes | None = None) -> list[str]:
    """Return the generic checks a changed file suggests, in ``CHECK_CODES`` order.

    Without content, or with more than ``MAX_CONTENT_BYTES`` of it, only the path is used.
    """
    name = _name(path)
    text = ""
    if content is not None and len(content) <= MAX_CONTENT_BYTES and needs_content(path):
        text = content.decode("utf-8", "replace")
    found: set[str] = set()
    if name.endswith(_SQL):
        statements = _SQL_NOISE.sub(" ", text)
        if _SQL_INDEX.search(statements):
            found.add("sql_index")
        folders = path.lower().split("/")[:-1]
        if (
            not _MIGRATION_FOLDERS.isdisjoint(folders)
            or _MIGRATION_NAME.match(name)
            or _SQL_TABLE_CHANGE.search(statements)
        ):
            found.add("sql_migration")
    elif _is_dockerfile(name):
        if _DOCKER_PIN.search(text):
            found.add("deployment_pin")
    elif name in ("chart.yaml", "chart.yml", "chart.lock"):
        if _CHART_VERSION.search(text):
            found.add("deployment_pin")
    elif name.endswith(_YAML) and (
        _IMAGE_PIN.search(text)
        or _REVISION_PIN.search(text)
        or (_TAG_VALUE.search(text) and _IMAGE_CONTEXT.search(text))
    ):
        found.add("deployment_pin")
    if name.endswith(_CONFIGURATION):
        found.add("configuration")
    return [code for code in CHECK_CODES if code in found]


def historical_pins(path: str, content: bytes | None) -> list[str]:
    """Only retain commit prefixes, never historic manifest text or other scalar values."""
    if not content or not path.lower().endswith((".yaml", ".yml")):
        return []
    pins, complete = revision_pins(content.decode("utf-8", errors="replace"), limit=32)
    return sorted({pin.prefix for pin in pins}) if complete else []
