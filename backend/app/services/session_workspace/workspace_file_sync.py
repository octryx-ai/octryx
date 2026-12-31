"""Mirroring single file writes and deletes into durable storage. The local write is authoritative: a failed mirror is
reported in the result and never rolls the local workspace back."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ...models import Session
from ..error_facts import error_text
from ..session_contracts.workspace_objects import workspace_current_object_key
from ..session_contracts.workspace_sync_policy import WorkspaceSyncPolicy
from .workspace_file_selection import is_excluded_from_sync, path_within_root
from .workspace_storage import (
    delete_workspace_storage_object,
    put_workspace_storage_object,
    resolve_session_workspace_storage_config,
)
from .workspace_storage_binding import record_workspace_storage_once
from .workspace_sync_settings import resolve_workspace_sync_policy


async def sync_workspace_file_after_write(
    *,
    db: AsyncSession | None,
    session_id: str | None,
    workspace_root: str | Path | None,
    file_path: str | Path,
    content_type: str = "application/octet-stream",
    put_object_func=put_workspace_storage_object,
    resolve_config_func=resolve_session_workspace_storage_config,
) -> dict[str, Any]:
    if db is None:
        return {"status": "skipped", "reason": "db_unavailable"}
    if not session_id:
        return {"status": "skipped", "reason": "session_id_unavailable"}
    if not workspace_root:
        return {"status": "skipped", "reason": "workspace_root_unavailable"}

    root = Path(workspace_root).expanduser().resolve()
    target = Path(file_path).expanduser().resolve()
    if not path_within_root(root, target):
        return {"status": "error", "error": "file_path_outside_workspace"}
    if not target.is_file():
        return {"status": "skipped", "reason": "not_a_file"}

    try:
        config = await resolve_config_func(db)
        if not config.enabled:
            return {"status": "skipped", "reason": "storage_disabled"}
        policy = await resolve_workspace_sync_policy(db)
        if is_excluded_from_sync(root, target, policy=policy):
            return {"status": "skipped", "reason": "excluded_by_sync_policy"}

        session = await db.get(Session, session_id)
        if session is None:
            return {"status": "skipped", "reason": "session_not_found"}
        await record_workspace_storage_once(db, session, config)

        relative_path = target.relative_to(root).as_posix()
        object_key = workspace_current_object_key(config, session_id=session_id, relative_path=relative_path)
        payload = target.read_bytes()
        stored = put_object_func(config, object_key=object_key, payload=payload, content_type=content_type)
    except Exception as exc:  # any database, disk or storage client failure is a result; the local write stands
        return {"status": "error", "error": error_text("workspace_file_sync_failed", exc)}

    return {
        "status": "synced",
        "backend": config.backend,
        "bucket": config.bucket,
        "key": stored.key,
        "relative_path": relative_path,
        "size_bytes": stored.size_bytes,
    }


async def sync_workspace_files_after_write(
    *,
    db: AsyncSession | None,
    session_id: str | None,
    workspace_root: str | Path | None,
    file_paths: list[str | Path],
    policy: WorkspaceSyncPolicy | None = None,
    resolve_config_func=resolve_session_workspace_storage_config,
) -> dict[str, Any]:
    root = Path(workspace_root or "").expanduser().resolve() if workspace_root else None
    results = [
        await sync_workspace_file_after_write(
            db=db,
            session_id=session_id,
            workspace_root=workspace_root,
            file_path=file_path,
            resolve_config_func=resolve_config_func,
        )
        for file_path in file_paths
        if root is None
        or policy is None
        or not is_excluded_from_sync(root, Path(file_path).expanduser().resolve(), policy=policy)
    ]
    errors = [item for item in results if item.get("status") == "error"]
    synced = [item for item in results if item.get("status") == "synced"]
    skipped = [item for item in results if item.get("status") == "skipped"]
    if errors:
        return {"status": "error", "synced": len(synced), "skipped": len(skipped), "errors": errors}
    if synced:
        return {"status": "synced", "synced": len(synced), "skipped": len(skipped), "files": synced}
    return skipped[0] if skipped else {"status": "skipped", "reason": "no_files"}


async def sync_workspace_paths_after_delete(
    *,
    db: AsyncSession | None,
    session_id: str | None,
    relative_paths: list[str],
    delete_object_func=delete_workspace_storage_object,
    resolve_config_func=resolve_session_workspace_storage_config,
) -> dict[str, Any]:
    if db is None:
        return {"status": "skipped", "reason": "db_unavailable"}
    if not session_id:
        return {"status": "skipped", "reason": "session_id_unavailable"}
    if not relative_paths:
        return {"status": "skipped", "reason": "no_paths"}

    try:
        config = await resolve_config_func(db)
        if not config.enabled:
            return {"status": "skipped", "reason": "storage_disabled"}

        # Every key is built before the first delete: one path outside the workspace refuses the whole batch.
        object_keys = [
            workspace_current_object_key(config, session_id=session_id, relative_path=relative_path)
            for relative_path in sorted(set(relative_paths))
        ]
        for object_key in object_keys:
            delete_object_func(config, object_key=object_key)
    except Exception as exc:  # any database or storage client failure is a result; the local delete stands
        return {"status": "error", "error": error_text("workspace_delete_sync_failed", exc)}

    return {
        "status": "synced",
        "backend": config.backend,
        "bucket": config.bucket,
        "deleted": len(object_keys),
        "keys": object_keys,
    }


__all__ = [
    "sync_workspace_file_after_write",
    "sync_workspace_files_after_write",
    "sync_workspace_paths_after_delete",
]
