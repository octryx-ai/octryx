"""Session workspace settings, root resolution and the operations offered on a session's workspace."""

from __future__ import annotations

import asyncio
import logging
import os
import shutil
import tempfile
from pathlib import Path
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ...models import Session
from ...time_utils import utc_now
from ..background_worker_state import record_background_worker_failure, record_background_worker_success
from ..config_store.values import get_system_config_value, set_system_config_value
from ..session_contracts.metadata import get_session_metadata_text, set_session_metadata_value
from ..snapshot import SnapshotService
from .workspace_cleanup import remove_expired_workspaces, session_in_use
from .workspace_files import clear_workspace, delete_paths, log_workspace_sync_error, move_paths, rename_path
from .workspace_paths import ensure_workspace_path, safe_segment
from .workspace_restore import restore_session_workspace_from_storage
from .workspace_storage_binding import require_valid_metadata
from .workspace_tree import search_workspace_entries as search_session_workspace_entries
from .workspace_tree import serialize_workspace_children, workspace_entry_for_path

logger = logging.getLogger(__name__)

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_SESSION_WORKSPACE_BASE_DIR = (Path(tempfile.gettempdir()) / "octryx-session-workspaces").resolve()
DEFAULT_SESSION_WORKSPACE_MAX_AGE_HOURS = 24
SESSION_WORKSPACE_METADATA_KEY = "workspace_root"
AGENT_SESSION_WORKSPACE_BASE_DIR_KEY = "agent.session_workspace_base_dir"
AGENT_SESSION_WORKSPACE_MAX_AGE_HOURS_KEY = "agent.session_workspace_max_age_hours"
SESSION_WORKSPACE_BASE_DIR_ENV = "OCTRYX_SESSION_WORKSPACE_BASE_DIR"
SESSION_WORKSPACE_MAX_AGE_HOURS_ENV = "OCTRYX_SESSION_WORKSPACE_MAX_AGE_HOURS"


def _get_configured_workspace_root(session: Session) -> Path | None:
    configured = get_session_metadata_text(session, SESSION_WORKSPACE_METADATA_KEY)
    if not configured:
        return None
    return Path(configured).expanduser().resolve()


def _normalize_base_dir(raw_value: str | None) -> Path:
    text = str(raw_value or "").strip()
    candidate = Path(text).expanduser() if text else DEFAULT_SESSION_WORKSPACE_BASE_DIR
    resolved = candidate.resolve() if candidate.is_absolute() else (REPO_ROOT / candidate).resolve()
    resolved.mkdir(parents=True, exist_ok=True)
    return resolved


def _bounded_hours(raw_value: str | None) -> int:
    try:
        parsed = int(str(raw_value or "").strip())
    except (TypeError, ValueError):
        parsed = DEFAULT_SESSION_WORKSPACE_MAX_AGE_HOURS
    return max(0, min(parsed, 24 * 365))


async def default_session_workspace_root(db: AsyncSession, session_id: str) -> Path:
    base_dir = await get_session_workspace_base_dir(db)
    root = (base_dir / safe_segment(session_id)).resolve()
    if base_dir not in root.parents and root != base_dir:
        raise ValueError("Session workspace must stay inside the configured base directory")
    return root


async def get_session_workspace_base_dir(db: AsyncSession) -> Path:
    configured = await get_system_config_value(db, AGENT_SESSION_WORKSPACE_BASE_DIR_KEY)
    return _normalize_base_dir(configured or os.environ.get(SESSION_WORKSPACE_BASE_DIR_ENV))


async def get_session_workspace_max_age_hours(db: AsyncSession) -> int:
    configured = await get_system_config_value(db, AGENT_SESSION_WORKSPACE_MAX_AGE_HOURS_KEY)
    return _bounded_hours(configured or os.environ.get(SESSION_WORKSPACE_MAX_AGE_HOURS_ENV))


async def resolve_session_workspace_root(
    db: AsyncSession,
    session: Session,
    *,
    create: bool = True,
) -> Path:
    root = _get_configured_workspace_root(session)
    if root is None:
        root = await default_session_workspace_root(db, session.id)
    if create:
        root.mkdir(parents=True, exist_ok=True)
    return root


async def ensure_session_workspace_root(db: AsyncSession, session: Session, *, create: bool = True) -> Path:
    if not create:
        return await resolve_session_workspace_root(db, session, create=False)
    require_valid_metadata(session)
    root = await resolve_session_workspace_root(db, session)
    if _get_configured_workspace_root(session) is None:
        set_session_metadata_value(session, SESSION_WORKSPACE_METADATA_KEY, str(root))
        await db.flush()
    restore_result = await restore_session_workspace_from_storage(db=db, session=session, workspace_root=root)
    log_workspace_sync_error("restore", restore_result)
    return root


async def get_session_workspace_root(
    db: AsyncSession,
    session_id: str,
    *,
    create: bool = True,
) -> Path:
    session = await db.get(Session, session_id)
    if session is None:
        raise ValueError(f"Unknown session: {session_id}")
    return await ensure_session_workspace_root(db, session, create=create)


def serialize_session_workspace_children(
    workspace_root: Path,
    *,
    relative_path: str = "",
) -> list[dict[str, Any]]:
    root = workspace_root.resolve()
    if not root.exists():
        return []
    target = ensure_workspace_path(root, relative_path)
    return serialize_workspace_children(root, target)


async def create_workspace_directory(db: AsyncSession, session_id: str, relative_path: str) -> Path:
    workspace_root = await get_session_workspace_root(db, session_id)
    target = ensure_workspace_path(workspace_root, relative_path)
    target.mkdir(parents=True, exist_ok=True)
    return target


async def rename_workspace_path(db: AsyncSession, session_id: str, path: str, new_name: str) -> Path:
    workspace_root = await get_session_workspace_root(db, session_id)
    return await rename_path(db, session_id, workspace_root, path=path, new_name=new_name)


async def move_workspace_paths(
    db: AsyncSession,
    session_id: str,
    paths: list[str],
    target_directory: str,
) -> list[Path]:
    workspace_root = await get_session_workspace_root(db, session_id)
    return await move_paths(db, session_id, workspace_root, paths=paths, target_directory=target_directory)


async def delete_workspace_paths(db: AsyncSession, session_id: str, paths: list[str]) -> int:
    workspace_root = await get_session_workspace_root(db, session_id)
    return await delete_paths(db, session_id, workspace_root, paths=paths)


async def clean_session_workspace(db: AsyncSession, session_id: str) -> dict[str, Any]:
    workspace_root = await get_session_workspace_root(db, session_id)
    removed = await clear_workspace(db, session_id, workspace_root)
    return {"rootPath": str(workspace_root), "removed": removed}


async def delete_session_workspace(db: AsyncSession, session_id: str) -> bool:
    try:
        workspace_root = await get_session_workspace_root(db, session_id, create=False)
    except ValueError:
        workspace_root = await default_session_workspace_root(db, session_id)
    if workspace_root.exists():
        shutil.rmtree(workspace_root, ignore_errors=True)
        return True
    return False


async def cleanup_expired_session_workspaces(db: AsyncSession) -> dict[str, Any]:
    max_age_hours = await get_session_workspace_max_age_hours(db)
    base_dir = await get_session_workspace_base_dir(db)
    deleted, skipped = await remove_expired_workspaces(db, base_dir, max_age_hours=max_age_hours)
    return {
        "baseDir": str(base_dir),
        "maxAgeHours": max_age_hours,
        "deleted": deleted,
        "skipped": skipped,
    }


class SessionWorkspaceCleanupWorker:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession], interval_seconds: int = 3600) -> None:
        self._session_factory = session_factory
        self._interval_seconds = max(300, int(interval_seconds))
        self._task: asyncio.Task | None = None

    async def start(self) -> None:
        if self._task is None:
            self._task = asyncio.create_task(self._run_loop(), name="session-workspace-cleanup")

    async def stop(self) -> None:
        if self._task is None:
            return
        self._task.cancel()
        try:
            await self._task
        except asyncio.CancelledError:
            pass
        self._task = None

    async def run_once(self) -> dict[str, Any]:
        started_at = utc_now()
        try:
            async with self._session_factory() as db:
                result = await cleanup_expired_session_workspaces(db)
                result["snapshotsPruned"] = await SnapshotService.prune_old_snapshots(
                    in_use=lambda session_id: session_in_use(db, session_id)
                )
            await record_background_worker_success(
                self._session_factory,
                worker_name="session_workspace_cleanup_worker",
                owner="sessions",
                started_at=started_at,
                result=result,
            )
            return result
        except Exception as exc:
            await record_background_worker_failure(
                self._session_factory,
                worker_name="session_workspace_cleanup_worker",
                owner="sessions",
                started_at=started_at,
                error=exc,
            )
            raise

    async def _run_loop(self) -> None:
        while True:
            try:
                await self.run_once()
            except Exception:  # a failed round must not end the loop; the next one retries
                logger.exception("Session workspace cleanup failed")
            await asyncio.sleep(self._interval_seconds)


async def save_session_workspace_settings(
    db: AsyncSession,
    *,
    base_dir: str | None = None,
    max_age_hours: int | None = None,
) -> None:
    if base_dir is not None:
        normalized = str(base_dir or "").strip()
        await set_system_config_value(
            db,
            key=AGENT_SESSION_WORKSPACE_BASE_DIR_KEY,
            value=str(_normalize_base_dir(normalized)),
            description="Base directory used for isolated per-session workspaces.",
        )
    if max_age_hours is not None:
        value = _bounded_hours(str(max_age_hours))
        await set_system_config_value(
            db,
            key=AGENT_SESSION_WORKSPACE_MAX_AGE_HOURS_KEY,
            value=str(value),
            description="Maximum age in hours before temporary session workspaces are cleaned up.",
        )


__all__ = [
    "AGENT_SESSION_WORKSPACE_BASE_DIR_KEY",
    "AGENT_SESSION_WORKSPACE_MAX_AGE_HOURS_KEY",
    "DEFAULT_SESSION_WORKSPACE_BASE_DIR",
    "DEFAULT_SESSION_WORKSPACE_MAX_AGE_HOURS",
    "REPO_ROOT",
    "SESSION_WORKSPACE_BASE_DIR_ENV",
    "SESSION_WORKSPACE_MAX_AGE_HOURS_ENV",
    "SESSION_WORKSPACE_METADATA_KEY",
    "SessionWorkspaceCleanupWorker",
    "clean_session_workspace",
    "cleanup_expired_session_workspaces",
    "create_workspace_directory",
    "default_session_workspace_root",
    "delete_session_workspace",
    "delete_workspace_paths",
    "ensure_session_workspace_root",
    "ensure_workspace_path",
    "get_session_workspace_base_dir",
    "get_session_workspace_max_age_hours",
    "get_session_workspace_root",
    "move_workspace_paths",
    "rename_workspace_path",
    "resolve_session_workspace_root",
    "save_session_workspace_settings",
    "search_session_workspace_entries",
    "serialize_session_workspace_children",
    "workspace_entry_for_path",
]
