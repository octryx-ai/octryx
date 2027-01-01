"""Record the protected structure of an already published snapshot from a trusted ``git archive`` of its commit."""

from __future__ import annotations

import asyncio
import io
import os
import tarfile
import zlib
from pathlib import Path

from ..models import CodeRepository, KnowledgeSourceConnector
from .code_intelligence.protected_structure import write_protected
from .code_intelligence.snapshot_history import snapshot_revision
from .code_intelligence.storage_runtime import repository_storage_dir
from .knowledge.sources.sync.git_config import HEAD_COMMIT, GitScope
from .knowledge.sources.sync.git_rest_scan import scan
from .knowledge.sources.sync.git_snapshot import SnapshotEntry, SnapshotLimits, read_snapshot
from .snapshot_graph import protected_counts


def _archive_commit(archive: bytes) -> str | None:
    # The commit id ``git archive`` writes into the global header.
    try:
        with tarfile.open(fileobj=io.BytesIO(archive), mode="r:gz") as tar:
            return tar.pax_headers.get("comment")
    except (tarfile.TarError, zlib.error, EOFError, OSError):
        return None


def _counts(archive: bytes, limits: SnapshotLimits, binary: str, root: Path) -> dict[str, int]:
    entries = scan(binary, list(read_snapshot(archive, limits=limits, strip_top_level=False)))
    if not _matches(entries, root):
        raise ValueError("the archive differs from the published snapshot")
    return {path: count for path, count in protected_counts(entries).items() if not os.path.lexists(root / path)}


def _matches(entries: tuple[SnapshotEntry, ...], root: Path) -> bool:
    shared = [e for e in entries if e.skip is None and (root / e.path).is_file()]
    return bool(shared) and all((root / e.path).read_bytes() == e.data for e in shared)


async def backfill_protected(db, *, repository_id: str, archive: bytes, binary: str) -> dict[str, object]:
    # Use the scan, limits and counts of a normal sync. Refuse anything but the current published commit.
    if not binary:
        raise ValueError("the secret scanner is not configured")
    repo = await db.get(CodeRepository, repository_id)
    revision = snapshot_revision(repo) if repo else None
    if revision is None or repo.last_indexed_commit != revision:
        raise ValueError("the repository has no published snapshot")
    source_id = ((repo.config_json or {}).get("central_source") or {}).get("connector_id")
    source = await db.get(KnowledgeSourceConnector, source_id) if source_id else None
    if source is None or source.project_id != repo.project_id or source.scope.get(HEAD_COMMIT) != revision:
        raise ValueError("the snapshot is not the current commit of its source")
    directory = repository_storage_dir(repo.id)
    root = directory / repo.project_id / repo.id / revision
    if Path(repo.repo_root) != root or root.is_symlink() or not root.is_dir():
        raise ValueError("the published snapshot is not in the managed storage")
    if await asyncio.to_thread(_archive_commit, archive) != revision:
        raise ValueError("the archive is not of the published commit")
    limits = GitScope.load(source.scope).limits
    counts = await asyncio.to_thread(_counts, archive, limits, binary, root)
    await asyncio.to_thread(write_protected, directory, repo.id, revision, counts)
    return {"revision": revision, "protected_files": len(counts)}


__all__ = ["backfill_protected"]
