"""Reconciling a session workspace with durable storage, and the public interface of workspace sync. The local workspace
stays authoritative for execution; storage mirrors it."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ...models import Session
from ...time_utils import utc_now_aware
from ..error_facts import error_text
from ..session_contracts.workspace_objects import SessionWorkspaceStorageConfig, workspace_current_object_key
from ..session_contracts.workspace_sync_policy import (
    DEFAULT_SYNC_EXCLUDED_DIRS,
    DEFAULT_SYNC_EXCLUDED_GLOBS,
    DEFAULT_SYNC_MAX_FILE_COUNT,
    WorkspaceSyncPolicy,
)
from .workspace_file_selection import capture_workspace_file_snapshot, vanished_workspace_paths
from .workspace_file_sync import (
    sync_workspace_file_after_write,
    sync_workspace_files_after_write,
    sync_workspace_paths_after_delete,
)
from .workspace_storage import put_workspace_manifest, resolve_session_workspace_storage_config
from .workspace_storage_binding import record_workspace_storage_once
from .workspace_sync_settings import resolve_workspace_sync_policy, save_workspace_sync_policy_settings


async def sync_workspace_changes_since_snapshot(
    *,
    db: AsyncSession | None,
    session_id: str | None,
    workspace_root: str | Path | None,
    before_snapshot: dict[str, tuple[int, int]],
    policy: WorkspaceSyncPolicy | None = None,
) -> dict[str, Any]:
    if not workspace_root:
        return {"status": "skipped", "reason": "workspace_root_unavailable"}
    root = Path(workspace_root).expanduser().resolve()
    if not os.path.isdir(root):
        return {"status": "skipped", "reason": "workspace_root_unavailable"}
    sync_policy = policy or await resolve_workspace_sync_policy(db)
    after_snapshot = capture_workspace_file_snapshot(root, policy=sync_policy)
    changed_relative_paths = [
        relative_path
        for relative_path, state in after_snapshot.items()
        if before_snapshot.get(relative_path) != state
    ]
    write_sync = await sync_workspace_files_after_write(
        db=db,
        session_id=session_id,
        workspace_root=root,
        file_paths=[root / relative_path for relative_path in changed_relative_paths],
        policy=sync_policy,
    )
    deleted_relative_paths = vanished_workspace_paths(root, set(before_snapshot) - set(after_snapshot))
    delete_sync = await sync_workspace_paths_after_delete(
        db=db,
        session_id=session_id,
        relative_paths=deleted_relative_paths,
    )
    if write_sync.get("status") == "error" or delete_sync.get("status") == "error":
        return {"status": "error", "write": write_sync, "delete": delete_sync}
    if changed_relative_paths or deleted_relative_paths:
        return {
            "status": "synced",
            "changed": len(changed_relative_paths),
            "deleted": len(deleted_relative_paths),
            "write": write_sync,
            "delete": delete_sync,
        }
    return {"status": "skipped", "reason": "no_changes"}


def _build_manifest(
    config: SessionWorkspaceStorageConfig,
    *,
    session_id: str,
    snapshot: dict[str, tuple[int, int]],
    reason: str,
) -> dict[str, Any]:
    files = [
        {
            "path": relative_path,
            "size_bytes": size_bytes,
            "object_key": workspace_current_object_key(config, session_id=session_id, relative_path=relative_path),
        }
        for relative_path, (_mtime_ns, size_bytes) in sorted(snapshot.items())
    ]
    return {
        "schema_version": 1,
        "session_id": session_id,
        "backend": config.backend,
        "bucket": config.bucket,
        "prefix": config.prefix,
        "reason": str(reason or "manual").strip() or "manual",
        "synced_at": utc_now_aware().isoformat(),
        "file_count": len(files),
        "files": files,
    }


async def sync_workspace_full(
    *,
    db: AsyncSession | None,
    session_id: str | None,
    workspace_root: str | Path | None,
    reason: str = "manual",
    put_manifest_func=put_workspace_manifest,
    resolve_config_func=resolve_session_workspace_storage_config,
) -> dict[str, Any]:
    if db is None:
        return {"status": "skipped", "reason": "db_unavailable"}
    if not session_id:
        return {"status": "skipped", "reason": "session_id_unavailable"}
    root = Path(workspace_root).expanduser().resolve() if workspace_root else None
    if root is None or not root.is_dir():
        return {"status": "skipped", "reason": "workspace_root_unavailable"}

    try:
        config = await resolve_config_func(db)
        if not config.enabled:
            return {"status": "skipped", "reason": "storage_disabled"}

        session = await db.get(Session, session_id)
        if session is None:
            return {"status": "skipped", "reason": "session_not_found"}
        await record_workspace_storage_once(db, session, config)

        policy = await resolve_workspace_sync_policy(db)
        snapshot = capture_workspace_file_snapshot(root, policy=policy)
        write_sync = await sync_workspace_files_after_write(
            db=db,
            session_id=session_id,
            workspace_root=root,
            file_paths=[root / relative_path for relative_path in snapshot],
            policy=policy,
            resolve_config_func=resolve_config_func,
        )
        if write_sync.get("status") == "error":
            return {"status": "error", "write": write_sync}

        manifest = _build_manifest(config, session_id=session_id, snapshot=snapshot, reason=reason)
        manifest_object = put_manifest_func(config, session_id=session_id, manifest=manifest)
    except Exception as exc:  # any database, disk or storage client failure is a result; the turn or stop goes on
        return {"status": "error", "error": error_text("workspace_full_sync_failed", exc)}

    return {
        "status": "synced",
        "backend": config.backend,
        "bucket": config.bucket,
        "file_count": len(snapshot),
        "manifest_key": manifest_object.key,
        "write": write_sync,
    }


__all__ = [
    "DEFAULT_SYNC_EXCLUDED_DIRS",
    "DEFAULT_SYNC_EXCLUDED_GLOBS",
    "DEFAULT_SYNC_MAX_FILE_COUNT",
    "WorkspaceSyncPolicy",
    "capture_workspace_file_snapshot",
    "resolve_workspace_sync_policy",
    "save_workspace_sync_policy_settings",
    "sync_workspace_changes_since_snapshot",
    "sync_workspace_file_after_write",
    "sync_workspace_files_after_write",
    "sync_workspace_full",
    "sync_workspace_paths_after_delete",
]
