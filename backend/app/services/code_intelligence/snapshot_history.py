"""File-level leads for immutable archive checkouts, stored outside the source tree by the operator."""

from __future__ import annotations

import hashlib
import json
import re
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from typing import Any

from .storage_runtime import repository_storage_dir

MAX_INDEX_BYTES = 16_000_000
MAX_TOTAL_INDEX_BYTES = 64_000_000


class _RequestIndexes:
    # The history indexes one request has parsed. An index that cannot be used is not read again either.

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._remaining = MAX_TOTAL_INDEX_BYTES
        self._indexes: dict[Path, dict[str, Any] | None] = {}

    def load(self, path: Path) -> dict[str, Any]:
        with self._lock:
            if path not in self._indexes:
                self._indexes[path] = None
                size = _index_size(path, self._remaining)
                self._remaining -= size
                self._indexes[path] = _parse_index(path)
            data = self._indexes[path]
        if data is None:
            raise ValueError("history index is not usable")
        return data


_request_indexes: ContextVar[_RequestIndexes | None] = ContextVar("history_indexes", default=None)


@contextmanager
def history_cache() -> Iterator[None]:
    # Parse each index at most once inside this block, also from ``asyncio.to_thread``, and bound their total size.
    if _request_indexes.get() is not None:
        yield
        return
    token = _request_indexes.set(_RequestIndexes())
    try:
        yield
    finally:
        _request_indexes.reset(token)


def load_history_index(path: Path) -> dict[str, Any]:
    # Return the parsed index at ``path``. Callers must not change it, because a request shares it.
    # Raises ``OSError`` or ``ValueError`` when it is missing, malformed or over a size limit. This blocks, so
    # async callers use a thread.
    if (cache := _request_indexes.get()) is not None:
        return cache.load(path)
    _index_size(path, MAX_INDEX_BYTES)
    return _parse_index(path)


def _index_size(path: Path, limit: int) -> int:
    size = path.stat().st_size
    if size > min(MAX_INDEX_BYTES, limit):
        raise ValueError("history index is over its size limit")
    return size


def _parse_index(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_bytes())
    if not isinstance(data, dict):
        raise ValueError("history index is not an object")
    return data


def snapshot_revision(repo) -> str | None:
    if getattr(repo, "provider", None) != "knowledge_snapshot":
        return None
    root = Path(repo.repo_root)
    if root.parts[-3:-1] != (repo.project_id, repo.id) or not re.fullmatch(r"[0-9a-f]{40}(?:[0-9a-f]{24})?", root.name):
        return None
    return root.name


def snapshot_history(repo, revision, path):
    missing = {"commits": [], "warnings": ["snapshot_history_unavailable"]}
    if not revision or snapshot_revision(repo) != revision or not path:
        return missing
    root = Path(repo.repo_root).resolve()
    try:
        file = (root / path).resolve()
        if not file.is_relative_to(root) or file.stat().st_size > 8_000_000:
            return missing
        data = load_history_index(repository_storage_dir(repo.id) / f"history-{revision}.json")
        entry = data["files"][path]
        if data["revision"] != revision or entry["digest"] != hashlib.sha256(file.read_bytes()).hexdigest():
            return missing
        history = entry["history"]
        if any(row["basis"] != "file_history" for row in history["commits"]):
            return missing
        result = {"commits": history["commits"][:5], "warnings": [*history["warnings"], "snapshot_file_history_only"]}
        if "lineage" in history:
            result["lineage"] = [row for row in history["lineage"][:32] if row.get("basis") == "first_parent"]
        return result
    except (OSError, KeyError, TypeError, ValueError):
        return missing


def attach_ticket_keys(repository_id, revision, nodes, files):
    if not revision or not re.fullmatch(r"[a-f0-9]{40}(?:[a-f0-9]{24})?", revision):
        return
    try:
        data = load_history_index(repository_storage_dir(repository_id) / f"history-{revision}.json")
        if data["revision"] != revision:
            return
        for node in nodes:
            if node.get("kind") != "file":
                continue
            path = node.get("path") or node.get("label")
            record = data["files"].get(path)
            if not record or path not in files or files[path].file_hash != record["digest"]:
                continue
            keys = sorted(
                {
                    k
                    for c in record["history"]["commits"][:5]
                    for k in c["references"]
                    if re.fullmatch(r"[A-Z][A-Z0-9]{1,9}-[1-9]\d{0,8}", k)
                }
            )
            if keys:
                node["metadata"] = {**(node.get("metadata") or {}), "ticket_keys": "|" + "|".join(keys) + "|"}
    except (OSError, KeyError, ValueError, TypeError, AttributeError):
        return
