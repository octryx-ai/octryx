"""Source text of indexed files, returned only when it is exactly the text a published graph run was built from."""
# The extractor stores the SHA-256 of the text it read. Every candidate text is compared with that digest, so an
# incomplete chunk, a moved checkout or an edited row yields no text instead of a wrong one.

from __future__ import annotations

import asyncio
import hashlib
from collections.abc import Collection, Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import CodeGraphChunk, CodeGraphFile, CodeRepository
from app.services.code_intelligence.contract_checkout import managed_checkout, read_checkout_text
from app.services.code_intelligence.workspace_scope import RepositoryGraph, WorkspaceScope, scoped_rows

# The indexer skips larger source files, so a larger one is never part of a run.
MAX_FILE_BYTES = 512_000
MAX_TOTAL_BYTES = 8_000_000
MAX_SPANS = 5000
_ID_BATCH = 500


@dataclass(frozen=True)
class _IndexedFile:
    id: str
    path: str
    line_count: int
    size_bytes: int
    digest: str


async def load_verified_sources(
    db: AsyncSession, scope: WorkspaceScope, graph: RepositoryGraph, paths: Collection[str]
) -> dict[str, str]:
    # Return the text per path. A path without verifiable text is absent. The caller bounds ``paths``.
    files = await _indexed_files(db, scope, graph, paths)
    if not files:
        return {}
    checkout = await _checkout(db, scope, graph)
    texts: dict[str, str] = {}
    remaining = MAX_TOTAL_BYTES
    for file in files:
        if file.size_bytes > remaining:
            continue
        text = await _stored_text(db, scope, graph, file) if file.line_count else None
        if not _is_indexed_text(text, file) and checkout is not None:
            text = await asyncio.to_thread(read_checkout_text, checkout, file.path, max_bytes=MAX_FILE_BYTES)
        if text is not None and _is_indexed_text(text, file):
            texts[file.path] = text
            remaining -= file.size_bytes
    return texts


async def _indexed_files(db, scope, graph, paths: Collection[str]) -> list[_IndexedFile]:
    if not paths:
        return []
    file = CodeGraphFile
    columns = (
        file.id, file.file_path, file.line_count, file.size_bytes,
        file.file_metadata["content_sha256"].as_string().label("digest"),
    )
    statement = scoped_rows(select(*columns), file, scope, [graph]).where(
        file.file_path.in_(sorted(paths)), file.is_stale.is_(False), file.is_binary.is_(False)
    )
    rows = (await db.execute(statement.order_by(file.file_path))).all()
    return [
        _IndexedFile(row.id, row.file_path, row.line_count, row.size_bytes, row.digest)
        for row in rows
        if row.digest and 0 < (row.size_bytes or 0) <= MAX_FILE_BYTES and row.line_count is not None and 0 <= row.line_count <= MAX_FILE_BYTES + 1
    ]


async def _checkout(db, scope: WorkspaceScope, graph: RepositoryGraph) -> Path | None:
    repo = await db.scalar(
        select(CodeRepository).where(
            CodeRepository.id == graph.repository_id,
            CodeRepository.project_id == scope.workspace_id,
            CodeRepository.is_active.is_(True),
        )
    )
    return managed_checkout(repo) if repo is not None else None


async def _stored_text(db, scope, graph, file: _IndexedFile) -> str | None:
    chunk = CodeGraphChunk
    spans = scoped_rows(select(chunk.id, chunk.line_start, chunk.line_end), chunk, scope, [graph]).where(
        chunk.source_file_id == file.id, chunk.path == file.path
    )
    ordered = spans.order_by(chunk.line_start, chunk.line_end.desc(), chunk.id).limit(MAX_SPANS)
    chosen = _covering((await db.execute(ordered)).all())
    chunks: list[Any] = []
    for start in range(0, len(chosen), _ID_BATCH):
        batch = scoped_rows(select(chunk.line_start, chunk.content), chunk, scope, [graph])
        chunks += (await db.execute(batch.where(chunk.id.in_(chosen[start : start + _ID_BATCH])))).all()
    return _assemble(((row.line_start, row.content) for row in chunks), file.line_count) if chunks else None


def _covering(spans: Iterable[Any]) -> list[str]:
    # Nested symbols repeat the lines of the symbol around them, so only spans that reach further are loaded.
    chosen, covered = [], 0
    for span in spans:
        if span.line_end > covered:
            chosen.append(span.id)
            covered = span.line_end
    return chosen


def _assemble(chunks: Iterable[tuple[int, str | None]], line_count: int) -> str | None:
    # Lines outside every chunk are assumed to be blank. The digest check rejects the text when they are not.
    lines = [""] * line_count
    for start, content in chunks:
        for number, line in enumerate((content or "").split("\n"), start):
            prefix = f"{number}: "
            if not 1 <= number <= line_count or not line.startswith(prefix):
                return None
            lines[number - 1] = line.removeprefix(prefix)
    return "\n".join(lines).removeprefix("\ufeff")


def _is_indexed_text(text: str | None, file: _IndexedFile) -> bool:
    return text is not None and hashlib.sha256(text.encode("utf-8", errors="replace")).hexdigest() == file.digest


__all__ = ["MAX_FILE_BYTES", "MAX_TOTAL_BYTES", "load_verified_sources"]
