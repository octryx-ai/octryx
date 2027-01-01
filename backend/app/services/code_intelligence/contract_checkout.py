"""Bounded reads from the checkouts the platform itself manages: a repository mirror or a Knowledge snapshot."""
# The path of a checkout is derived from platform settings. The path stored on the repository is only compared with it,
# so a repository that points anywhere else is never read.

from __future__ import annotations

import os
import stat
from pathlib import Path

from app.models import CodeRepository
from app.services.code_intelligence.mirror import mirror_path
from app.services.code_intelligence.snapshot_history import snapshot_revision
from app.services.code_intelligence.storage_runtime import _code_intelligence_root


def managed_checkout(repo: CodeRepository) -> Path | None:
    if not repo.project_id:
        return None
    revision = snapshot_revision(repo)
    if revision:
        expected = _code_intelligence_root() / repo.id / repo.project_id / repo.id / revision
    else:
        expected = mirror_path(repo)
    return expected if expected is not None and str(expected) == repo.repo_root else None


def read_checkout_text(root: Path, path: str, *, max_bytes: int) -> str | None:
    # Decode one regular file as the graph extractor does. Links and oversized files are refused.
    target = root / path
    try:
        if target.resolve(strict=True) != root.resolve(strict=True) / path:
            return None
        # A link or pipe put in place after the check above must neither be followed nor block.
        descriptor = os.open(target, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
        with os.fdopen(descriptor, "rb") as stream:
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                return None
            data = stream.read(max_bytes + 1)
    except (OSError, RuntimeError, ValueError):
        return None
    if len(data) > max_bytes:
        return None
    return data.decode("utf-8-sig", errors="replace").replace("\r\n", "\n").replace("\r", "\n")


__all__ = ["managed_checkout", "read_checkout_text"]
