"""Leads from a commit pinned in one repository's manifest to the files that commit changed in another repository."""
# Only manifests whose text is exactly the indexed text are scanned. A pin resolves against the private file histories
# of the selected archives and the published commits, and only to a single commit of a single repository. Histories are
# bounded, so every result is an unverified lead and never an exact dependency.

from __future__ import annotations

import asyncio
import hashlib
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from octryx_code_intelligence.git_objects import COMMIT_ID
from octryx_code_intelligence.lineage import MAX_FILE_ROWS
from octryx_code_intelligence.revision_evidence import MANIFEST_SUFFIXES, CommitIndex, revision_pins
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import CodeGraphFile, CodeRepository
from app.services.code_intelligence.contract_checkout import managed_checkout, read_checkout_text
from app.services.code_intelligence.repository import can_read_repository
from app.services.code_intelligence.snapshot_history import load_history_index, snapshot_revision
from app.services.code_intelligence.storage_runtime import repository_storage_dir
from app.services.code_intelligence.workspace_scope import RepositoryGraph, WorkspaceScope, scoped_rows

# Limits of one read. The first three are shared between the published repositories.
MAX_MANIFESTS = 5000
MAX_MANIFEST_BYTES = 32_000_000
MAX_WORKSPACE_PINS = 2000
MAX_LINKS = 1000
MAX_FILES_PER_PIN = 50
MAX_FILE_BYTES = 1_000_000
MAX_HISTORY_BYTES = 16_000_000
MAX_TOTAL_HISTORY_BYTES = 64_000_000
_MAX_COMMITS = 5
_MAX_MATCHED_FILES = 2000
_ID_BATCH = 500
# Limits that leave the history of a repository unread. It could hold any pinned commit as well.
_UNREAD_HISTORY = frozenset({"history_limit", "history_unavailable"})


@dataclass(frozen=True)
class RevisionEvidence:
    links: tuple[dict[str, Any], ...] = ()
    ambiguous_pins: int = 0
    unresolved_pins: int = 0
    limits_reached: tuple[str, ...] = ()


@dataclass(frozen=True)
class _Pin:
    graph: RepositoryGraph
    path: str
    prefix: str


async def revision_links(db: AsyncSession, scope: WorkspaceScope) -> list[dict[str, Any]]:
    # Return one ``revision_link`` insight per manifest, pinned commit and file that the commit changed.
    # ``count`` is the number of such files, also when only the first ones are listed. An insight without
    # ``related_path`` names a known commit for which no indexed file is known.
    return list((await load_revision_evidence(db, scope)).links)


async def load_revision_evidence(db: AsyncSession, scope: WorkspaceScope) -> RevisionEvidence:
    if len(scope.published) < 2:
        return RevisionEvidence()
    repositories = await published_repositories(db, scope)
    graphs = [graph for graph in scope.published if graph.repository_id in repositories]
    limits: set[str] = set()
    pins = await _pins(db, scope, graphs, repositories, limits)
    if not pins:
        return RevisionEvidence(limits_reached=tuple(sorted(limits)))
    sources = [
        (graph.repository_id, graph.revision, snapshot_revision(repositories[graph.repository_id]) == graph.revision)
        for graph in graphs
        if graph.revision_kind == "commit" and COMMIT_ID.fullmatch(graph.revision or "")
    ]
    index = await asyncio.to_thread(_index_commits, {pin.prefix for pin in pins}, sources, limits)
    return await _resolve(db, scope, pins, index, limits)


async def published_repositories(db: AsyncSession, scope: WorkspaceScope) -> dict[str, CodeRepository]:
    rows = await db.scalars(
        select(CodeRepository).where(
            CodeRepository.id.in_([graph.repository_id for graph in scope.published]),
            CodeRepository.project_id == scope.workspace_id,
            CodeRepository.is_active.is_(True),
        )
    )
    return {repo.id: repo for repo in rows if can_read_repository(repo)}


async def _pins(
    db: AsyncSession,
    scope: WorkspaceScope,
    graphs: Sequence[RepositoryGraph],
    repositories: dict[str, CodeRepository],
    limits: set[str],
) -> list[_Pin]:
    pins: list[_Pin] = []
    share = max(1, len(graphs))
    for graph in graphs:
        root = managed_checkout(repositories[graph.repository_id])
        if root is None:
            continue
        rows = await _manifest_rows(db, scope, graph, limit=MAX_MANIFESTS // share + 1)
        if len(rows) > MAX_MANIFESTS // share:
            limits.add("manifest_limit")
            rows = rows[:-1]
        found = await asyncio.to_thread(
            _scan, root, rows, MAX_MANIFEST_BYTES // share, MAX_WORKSPACE_PINS // share, limits
        )
        pins += [_Pin(graph, path, prefix) for path, prefix in found]
    return pins


async def _manifest_rows(db, scope, graph, *, limit: int) -> list[tuple[str, str, int]]:
    file = CodeGraphFile
    name = func.lower(file.file_path)
    statement = scoped_rows(select(file.file_path, file.file_hash, file.size_bytes), file, scope, [graph]).where(
        file.is_stale.is_(False),
        file.is_binary.is_(False),
        file.file_hash.is_not(None),
        file.size_bytes.between(1, MAX_FILE_BYTES),
        or_(*(name.endswith(suffix, autoescape=True) for suffix in MANIFEST_SUFFIXES)),
    )
    rows = await db.execute(statement.order_by(file.file_path).limit(limit))
    return [(row.file_path, row.file_hash, row.size_bytes) for row in rows]


def _scan(
    root: Path, rows: Iterable[tuple[str, str, int]], max_bytes: int, max_pins: int, limits: set[str]
) -> list[tuple[str, str]]:
    found: dict[tuple[str, str], None] = {}
    for path, digest, size in rows:
        if size > max_bytes:
            limits.add("manifest_limit")
            continue
        max_bytes -= size
        text = read_checkout_text(root, path, max_bytes=MAX_FILE_BYTES)
        if text is None or not _is_indexed(text, digest):
            continue
        pins, complete = revision_pins(text)
        if not complete:
            limits.add("manifest_limit")
        for pin in pins:
            if len(found) >= max_pins and (path, pin.prefix) not in found:
                limits.add("pin_limit")
                return list(found)
            found[path, pin.prefix] = None
    return list(found)


def _is_indexed(text: str, digest: str) -> bool:
    # The index stores the digest of the raw bytes, while the reader drops the byte order mark and carriage returns.
    variants = (mark + body for body in (text, text.replace("\n", "\r\n")) for mark in ("", "\ufeff"))
    return any(hashlib.sha256(item.encode("utf-8", errors="replace")).hexdigest() == digest for item in variants)


async def historical_index(scope: WorkspaceScope, archives: dict, records: dict) -> CommitIndex:
    # Check pins against every published repository, including ones absent from the diff.
    prefixes = {pin for rows in records.values() for row in rows for pin in row.get("pins", ())}
    if not prefixes or len(prefixes) > MAX_WORKSPACE_PINS:
        return CommitIndex(())
    sources = [
        (g.repository_id, g.revision, g.repository_id in archives) for g in scope.published
        if g.revision_kind == "commit" and COMMIT_ID.fullmatch(g.revision or "")
    ]
    limits: set[str] = set()
    index = await asyncio.to_thread(_index_commits, prefixes, sources, limits)
    return CommitIndex(()) if limits else index


def _index_commits(
    prefixes: Iterable[str], sources: Iterable[tuple[str, str, bool]], limits: set[str]
) -> CommitIndex:
    index = CommitIndex(prefixes)
    remaining = MAX_TOTAL_HISTORY_BYTES
    for repository_id, revision, archived in sources:
        index.add(repository_id, revision)
        if not archived:
            continue
        try:
            history = repository_storage_dir(repository_id) / f"history-{revision}.json"
            size = history.stat().st_size
            if size > min(MAX_HISTORY_BYTES, remaining):
                limits.add("history_limit")
                continue
            remaining -= size
            rows = _history_rows(load_history_index(history), revision)
        except (OSError, AttributeError, KeyError, TypeError, ValueError):
            limits.add("history_unavailable")  # No history, or one that cannot be trusted as a whole.
            continue
        for commit, path, digest in rows:
            index.add(repository_id, commit, path, digest)
    return index


def _history_rows(data: Any, revision: str) -> list[tuple[str, str, str]]:
    if data["revision"] != revision:
        raise ValueError("history of another revision")
    rows = []
    for path, entry in data["files"].items():
        for row in entry["history"].get("lineage", [])[:MAX_FILE_ROWS]:
            if row["basis"] != "first_parent" or not COMMIT_ID.fullmatch(row["commit"]):
                raise ValueError("unexpected lineage entry")
            rows.append((row["commit"], path, entry["digest"]))
        for row in entry["history"]["commits"][:_MAX_COMMITS]:
            if row["basis"] != "file_history" or not COMMIT_ID.fullmatch(row["commit"]):
                raise ValueError("unexpected history entry")
            rows.append((row["commit"], path, entry["digest"]))
    return rows


async def _resolve(
    db: AsyncSession, scope: WorkspaceScope, pins: Sequence[_Pin], index: CommitIndex, limits: set[str]
) -> RevisionEvidence:
    links: list[dict[str, Any]] = []
    states = {"unique": 0, "ambiguous": 0, "unknown": 0}
    seen: set[tuple[str, str, str]] = set()
    changed: dict[tuple[str, str], list[str]] = {}
    # Read before the loop, which can add ``history_limit`` for the files of a commit that is already resolved.
    unread = not _UNREAD_HISTORY.isdisjoint(limits)
    for pin in pins:
        state, match = index.resolve(pin.prefix)
        if unread and state == "unique":
            state, match = "unknown", None
        states[state] += 1
        # A repository that names its own commit says nothing about another repository.
        if match is None or match.repository == pin.graph.repository_id:
            continue
        # A short and a long prefix can name the same commit.
        key = (pin.graph.repository_id, pin.path, match.commit)
        if key in seen:
            continue
        seen.add(key)
        target = (match.repository, match.commit)
        if target not in changed:
            changed[target] = await indexed_files(db, scope, match.repository, match.files, limits)
        files = changed[target]
        insight = {
            "kind": "revision_link",
            "code": "revision_pin",
            "repository": pin.graph.repository_id,
            "path": pin.path,
            "revision": pin.graph.revision,
            "related_repository": match.repository,
            "commit": match.commit,
        }
        rows = [{**insight, "related_path": path, "count": len(files)} for path in files[:MAX_FILES_PER_PIN]]
        links += rows or [insight]
        if len(links) > MAX_LINKS:
            limits.add("link_limit")
            break
    return RevisionEvidence(
        tuple(links[:MAX_LINKS]), states["ambiguous"], states["unknown"], tuple(sorted(limits))
    )


async def indexed_files(
    db: AsyncSession, scope: WorkspaceScope, repository_id: str, digests: Mapping[str, str], limits: set[str]
) -> list[str]:
    # The paths of ``digests`` that the published run still holds with the content their history was read for.
    graph = scope.find(repository_id)
    paths = sorted(digests)
    if len(paths) > _MAX_MATCHED_FILES:
        limits.add("history_limit")
        paths = paths[:_MAX_MATCHED_FILES]
    file = CodeGraphFile
    found: list[str] = []
    for start in range(0, len(paths), _ID_BATCH):
        statement = scoped_rows(select(file.file_path, file.file_hash), file, scope, [graph]).where(
            file.is_stale.is_(False), file.file_path.in_(paths[start : start + _ID_BATCH])
        )
        rows = (await db.execute(statement)).all()
        found += [row.file_path for row in rows if row.file_hash == digests[row.file_path]]
    return sorted(found)


__all__ = ["RevisionEvidence", "indexed_files", "load_revision_evidence", "published_repositories", "revision_links"]
