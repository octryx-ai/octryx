"""File changes inside a resolved session workspace, each mirrored to the workspace storage."""

from __future__ import annotations

import logging
import shutil
from pathlib import Path
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from .workspace_paths import ensure_path_within_root, ensure_workspace_path, safe_segment
from .workspace_sync import sync_workspace_files_after_write, sync_workspace_paths_after_delete

logger = logging.getLogger(__name__)


def log_workspace_sync_error(action: str, result: dict[str, Any]) -> None:
    if result.get("status") == "error":
        logger.warning("Session workspace %s sync failed: %s", action, result.get("error") or result.get("errors"))


def _remove_artifact(target: Path) -> None:
    if target.is_dir():
        shutil.rmtree(target)
        return
    target.unlink(missing_ok=True)


def _file_paths(target: Path) -> list[Path]:
    if target.is_file():
        return [target]
    if target.is_dir():
        return sorted((item for item in target.rglob("*") if item.is_file()), key=lambda item: item.as_posix())
    return []


def _relative_file_paths(workspace_root: Path, target: Path) -> list[str]:
    root = workspace_root.resolve()
    return [item.relative_to(root).as_posix() for item in _file_paths(target)]


async def _relocate(
    db: AsyncSession, session_id: str, workspace_root: Path, *, source: Path, target: Path, action: str,
) -> None:
    if target.exists():
        raise FileExistsError(str(target))
    old_relative_paths = _relative_file_paths(workspace_root, source)
    source.rename(target)
    write_sync = await sync_workspace_files_after_write(
        db=db,
        session_id=session_id,
        workspace_root=workspace_root,
        file_paths=_file_paths(target),
    )
    delete_sync = await sync_workspace_paths_after_delete(
        db=db,
        session_id=session_id,
        relative_paths=old_relative_paths,
    )
    log_workspace_sync_error(f"{action} write", write_sync)
    log_workspace_sync_error(f"{action} delete", delete_sync)


async def _remove(db: AsyncSession, session_id: str, workspace_root: Path, *, target: Path, action: str) -> None:
    old_relative_paths = _relative_file_paths(workspace_root, target)
    _remove_artifact(target)
    delete_sync = await sync_workspace_paths_after_delete(
        db=db,
        session_id=session_id,
        relative_paths=old_relative_paths,
    )
    log_workspace_sync_error(action, delete_sync)


async def rename_path(db: AsyncSession, session_id: str, workspace_root: Path, *, path: str, new_name: str) -> Path:
    source = ensure_workspace_path(workspace_root, path)
    if not source.exists():
        raise FileNotFoundError(path)
    target = ensure_path_within_root(
        workspace_root.resolve(),
        source.with_name(safe_segment(new_name)),
        error_message="Target must stay inside the workspace",
    )
    await _relocate(db, session_id, workspace_root, source=source, target=target, action="rename")
    return target


async def move_paths(
    db: AsyncSession, session_id: str, workspace_root: Path, *, paths: list[str], target_directory: str,
) -> list[Path]:
    destination_dir = ensure_workspace_path(workspace_root, target_directory)
    destination_dir.mkdir(parents=True, exist_ok=True)
    moved: list[Path] = []
    for raw_path in paths:
        source = ensure_workspace_path(workspace_root, raw_path)
        if not source.exists():
            continue
        target = ensure_path_within_root(
            workspace_root.resolve(),
            destination_dir / source.name,
            error_message="Move target must stay inside the workspace",
        )
        await _relocate(db, session_id, workspace_root, source=source, target=target, action="move")
        moved.append(target)
    return moved


async def delete_paths(db: AsyncSession, session_id: str, workspace_root: Path, *, paths: list[str]) -> int:
    targets = sorted(
        {ensure_workspace_path(workspace_root, raw_path) for raw_path in paths},
        key=lambda item: len(item.parts),
        reverse=True,
    )
    deleted = 0
    for target in targets:
        if not target.exists() or target == workspace_root:
            continue
        await _remove(db, session_id, workspace_root, target=target, action="delete")
        deleted += 1
    return deleted


async def clear_workspace(db: AsyncSession, session_id: str, workspace_root: Path) -> int:
    children = list(workspace_root.iterdir())
    for child in children:
        await _remove(db, session_id, workspace_root, target=child, action="clean")
    return len(children)


__all__ = ["clear_workspace", "delete_paths", "log_workspace_sync_error", "move_paths", "rename_path"]
