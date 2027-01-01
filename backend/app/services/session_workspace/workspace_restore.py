"""Restoring an empty session workspace from its mirrored files in durable storage. The files are collected outside the
workspace first and take its place in one step where the system allows it, so a failed restore can be repeated."""

from __future__ import annotations

import errno
import shutil
import stat
import tempfile
from pathlib import Path
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ...models import Session
from ..error_facts import error_text
from ..session_contracts.workspace_objects import SessionWorkspaceStorageConfig, session_workspace_object_prefix
from .workspace_file_selection import path_within_root
from .workspace_restore_in_place import fill_empty_root
from .workspace_storage import (
    get_workspace_storage_object,
    list_workspace_storage_objects,
    resolve_session_workspace_storage_config,
)
from .workspace_storage_binding import record_workspace_storage_once, require_valid_metadata

_STAGING_PREFIX = ".workspace-restore-"
# The workspace is a mount point, or the directory above it is not writable.
_ROOT_NOT_REPLACEABLE = frozenset({errno.EBUSY, errno.EXDEV, errno.EACCES, errno.EPERM, errno.EROFS})
_LOCAL_CONTENT = {"status": "skipped", "reason": "local_workspace_not_empty"}


def _download_files(
    staging: Path, config: SessionWorkspaceStorageConfig, *, current_prefix: str, keys: list[str], get_object_func
) -> list[str]:
    restored: list[str] = []
    for key in keys:
        relative_path = key.removeprefix(current_prefix)
        target = (staging / relative_path).resolve()
        if not path_within_root(staging, target):
            raise ValueError("Restored workspace path must stay inside the session workspace")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(get_object_func(config, object_key=key))
        restored.append(relative_path)
    return restored


def _create_staging(root: Path) -> Path:
    try:
        return Path(tempfile.mkdtemp(prefix=_STAGING_PREFIX, dir=root.parent))
    except OSError as exc:
        if exc.errno not in _ROOT_NOT_REPLACEABLE:
            raise
    return Path(tempfile.mkdtemp(prefix=_STAGING_PREFIX))


def _replace_empty_root(staging: Path, root: Path) -> bool:
    if staging.parent != root.parent:
        # Keep the private staging directory in the system temp area owner-only.
        return fill_empty_root(staging, root)
    staging.chmod(stat.S_IMODE(root.stat().st_mode))
    try:
        staging.rename(root)  # atomic, and refused when the workspace has content by now
    except OSError as exc:
        if exc.errno in (errno.ENOTEMPTY, errno.EEXIST):
            return False
        if exc.errno not in _ROOT_NOT_REPLACEABLE:
            raise
        staging.chmod(stat.S_IRWXU)  # private and readable again, whatever the workspace's own permissions are
        return fill_empty_root(staging, root)
    return True


async def _restore_files(
    db: AsyncSession,
    session: Session,
    root: Path,
    config: SessionWorkspaceStorageConfig,
    *,
    list_objects_func,
    get_object_func,
) -> list[str] | None:
    object_prefix = f"{session_workspace_object_prefix(config, session_id=session.id)}/workspace/current"
    current_prefix = f"{object_prefix}/"
    listed = [str(item.key or "") for item in list_objects_func(config, object_prefix=object_prefix)]
    keys = [key for key in listed if key.startswith(current_prefix)]
    if not keys:
        return []
    require_valid_metadata(session)
    staging = _create_staging(root)
    try:
        restored = _download_files(
            staging, config, current_prefix=current_prefix, keys=keys, get_object_func=get_object_func
        )
        if any(root.iterdir()):
            return None  # local content arrived during the download
        await record_workspace_storage_once(db, session, config)
        return restored if _replace_empty_root(staging, root) else None
    finally:
        shutil.rmtree(staging, ignore_errors=True)  # already gone after a successful rename


async def restore_session_workspace_from_storage(
    *,
    db: AsyncSession,
    session: Session,
    workspace_root: str | Path,
    resolve_config_func=resolve_session_workspace_storage_config,
    list_objects_func=list_workspace_storage_objects,
    get_object_func=get_workspace_storage_object,
) -> dict[str, Any]:
    root = Path(workspace_root).expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    if any(root.iterdir()):
        return dict(_LOCAL_CONTENT)

    try:
        config = await resolve_config_func(db)
        if not config.enabled:
            return {"status": "skipped", "reason": "storage_disabled"}
        restored = await _restore_files(
            db, session, root, config, list_objects_func=list_objects_func, get_object_func=get_object_func
        )
    except Exception as exc:  # any database, disk or storage client failure is a result; the session still opens
        return {"status": "error", "error": error_text("workspace_restore_failed", exc)}

    if restored is None:
        return dict(_LOCAL_CONTENT)
    if not restored:
        return {"status": "skipped", "reason": "no_remote_workspace"}
    return {
        "status": "restored",
        "backend": config.backend,
        "bucket": config.bucket,
        "file_count": len(restored),
        "files": restored,
    }


__all__ = ["restore_session_workspace_from_storage"]
