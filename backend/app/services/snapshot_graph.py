"""Publish admitted Git files only after a complete Knowledge pass. Never run repository code."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import re
from pathlib import Path
from tempfile import TemporaryDirectory

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import CodeRepository, KnowledgeSourceConnector
from ..models.project.knowledge_code_files import KnowledgeCodeFile
from .code_intelligence.graph_sync import external_inputs_changed
from .code_intelligence.indexing import run_code_index
from .code_intelligence.protected_structure import write_protected
from .code_intelligence.storage_runtime import repository_storage_dir
from .knowledge.sources.sync.git_paths import supported_path
from .knowledge.sources.sync.git_snapshot import OUTCOME_EXCLUDED
from .project_resource_policy import require_repository_operation

logger = logging.getLogger(__name__)


def _publish(directory: Path, revision: str, files, histories):
    if not re.fullmatch("[a-f0-9]{40}", revision):
        raise ValueError("invalid snapshot revision")
    target = directory / revision
    records = {}
    with TemporaryDirectory(dir=directory) as tmp:
        tree = Path(tmp) / "tree"
        tree.mkdir()
        for path, data in files.items():
            if not supported_path(path) or ".git" in path.split("/"):
                raise ValueError("unsafe repository path")
            dst = tree / path
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(data)
            if path in histories:
                records[path] = {"digest": hashlib.sha256(data).hexdigest(), "history": histories[path]}
        if target.exists():
            if target.is_symlink() or any(p.is_symlink() for p in target.rglob("*")):
                raise ValueError("unsafe existing snapshot")
            if {p.relative_to(target).as_posix() for p in target.rglob("*") if p.is_file()} != files.keys() or any(
                (target / name).read_bytes() != data for name, data in files.items()
            ):
                raise ValueError("changed immutable snapshot")
        else:
            tree.rename(target)
        index = Path(tmp) / "history.json"
        index.write_text(json.dumps({"revision": revision, "files": records}))
        index.replace(directory / f"history-{revision}.json")
    return target


async def _admitted_files(db, row, connector):
    file = KnowledgeCodeFile
    rows = await db.execute(
        select(file.path, file.blob_sha).where(
            file.project_id == row.project_id,
            file.connector_id == row.id,
            file.last_seen_commit == connector.commit,
            file.revision_id.is_not(None),
        )
    )
    admitted = dict(rows.all())
    files = {}
    for entry in connector.graph_entries:
        if entry.path in admitted and entry.skip is None and entry.data is not None:
            if entry.blob_sha != admitted[entry.path]:
                raise ValueError("Knowledge blob mismatch")
            files[entry.path] = entry.data
    if not files or files.keys() != admitted.keys():
        raise ValueError("incomplete Knowledge snapshot")
    return files


async def refresh_snapshot_graph(db, connector_id, connector, *, force=False):
    row = await db.get(KnowledgeSourceConnector, connector_id)
    revision = connector.commit
    if not row or not revision or row.state != "active" or row.scope.get("head_commit") != revision:
        return []
    repo = CodeRepository
    selected = select(repo).where(
        repo.project_id == row.project_id,
        repo.provider == "knowledge_snapshot",
        repo.is_active.is_(True),
        repo.config_json["central_source"]["connector_id"].as_string() == connector_id,
        repo.graph_backend.in_(("auto", "code_graph", "native")),
    )
    results = []
    for bound in list(await db.scalars(selected)):
        require_repository_operation(bound, "index")
        directory = repository_storage_dir(bound.id)
        target = directory / row.project_id / bound.id
        index = directory / f"history-{revision}.json"
        if (
            not force
            and bound.last_index_status == "ready"
            and bound.last_indexed_commit == revision
            and bound.repo_root == str(target / revision)
            and index.exists()
            and (target / revision).is_dir()
        ):
            try:
                if not await external_inputs_changed(db, bound.id, target / revision):
                    await _record_protected(directory, bound.id, connector)
                    continue
            except ValueError:
                await _record_graph_failure(db, bound)
                continue
        files = await _admitted_files(db, row, connector)
        histories = await connector.graph_histories(sorted(files))
        await db.refresh(row)
        if row.state != "active" or row.scope.get("head_commit") != revision:
            return results
        target.mkdir(parents=True, exist_ok=True)
        root = await asyncio.to_thread(_publish, target, revision, files, histories)
        (target / index.name).replace(index)
        await _record_protected(directory, bound.id, connector)
        bound.repo_root = str(root)
        try:
            result = await run_code_index(db, repository_id=bound.id, force=True, trigger="knowledge_sync")
        except ValueError:
            await _record_graph_failure(db, bound)
            continue
        persistence = result["snapshot"].get("artifacts", {}).get("code_graph", {}).get("persistence", {})
        if persistence.get("status") != "ready":
            bound.last_index_status = "error"
            await db.commit()
            raise ValueError("graph persistence failed")
        bound.last_indexed_commit = revision
        await db.commit()
        results.append({"files": len(files), "histories": len(histories), "revision": revision})
    return results


def protected_counts(entries) -> dict[str, int]:
    # Counts of the files a content scan excluded; every other entry has none.
    return {e.path: e.structure_count for e in entries if e.skip == OUTCOME_EXCLUDED and e.structure_count is not None}


async def _record_protected(directory: Path, repository_id: str, connector) -> None:
    counts = protected_counts(connector.graph_entries)
    try:
        await asyncio.to_thread(write_protected, directory, repository_id, connector.commit, counts)
    except (OSError, ValueError) as exc:
        # The counts are optional: a missing file reads as unknown, so the graph stays usable.
        logger.warning("protected structure not recorded for repository %s (%s)", repository_id, type(exc).__name__)


async def _record_graph_failure(db, bound):
    bound.last_index_status = "error"
    bound.last_index_error = "Knowledge graph refresh failed. Check repository and external graph inputs."
    logger.warning("Knowledge graph refresh failed for repository %s", bound.id)
    await db.commit()


async def after_knowledge_sync(db, connector_id, connector):
    try:
        async with AsyncSession(db.bind, expire_on_commit=False, join_transaction_mode="create_savepoint") as graph:
            await refresh_snapshot_graph(graph, connector_id, connector)
    except Exception as exc:
        # The source pass is committed. A graph failure must not fail ingestion or expire the source session rows.
        logger.warning("snapshot graph refresh failed for connector %s (%s)", connector_id, type(exc).__name__)
