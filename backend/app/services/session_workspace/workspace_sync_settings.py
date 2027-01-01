"""The configured workspace sync policy: reading it from and saving it to the system configuration."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ..config_store.values import get_system_config_value, set_system_config_value
from ..session_contracts.workspace_sync_policy import (
    DEFAULT_SYNC_EXCLUDED_DIRS,
    DEFAULT_SYNC_EXCLUDED_GLOBS,
    DEFAULT_SYNC_MAX_FILE_COUNT,
    WorkspaceSyncPolicy,
)
from ..system_config.constants import (
    AGENT_SESSION_WORKSPACE_SYNC_EXCLUDED_DIRS_KEY,
    AGENT_SESSION_WORKSPACE_SYNC_EXCLUDED_GLOBS_KEY,
    AGENT_SESSION_WORKSPACE_SYNC_MAX_FILE_COUNT_KEY,
    AGENT_SESSION_WORKSPACE_SYNC_MAX_FILE_SIZE_BYTES_KEY,
)

_MAX_FILE_SIZE_LIMIT_BYTES = 1024 * 1024 * 1024
_MAX_FILE_COUNT_LIMIT = 100000


def _parse_csv_set(value: Any) -> frozenset[str]:
    if isinstance(value, (list, tuple, set)):
        return frozenset(str(item).strip() for item in value if str(item).strip())
    return frozenset(item.strip() for item in str(value or "").split(",") if item.strip())


def _bounded_positive_int(value: Any, *, default: int, maximum: int) -> int:
    try:
        parsed = int(str(value or "").strip())
    except (TypeError, ValueError):
        return default
    return max(0, min(parsed, maximum))


async def resolve_workspace_sync_policy(db: AsyncSession | None) -> WorkspaceSyncPolicy:
    if db is None:
        return WorkspaceSyncPolicy()
    excluded_dirs = _parse_csv_set(await get_system_config_value(db, AGENT_SESSION_WORKSPACE_SYNC_EXCLUDED_DIRS_KEY))
    excluded_globs = _parse_csv_set(await get_system_config_value(db, AGENT_SESSION_WORKSPACE_SYNC_EXCLUDED_GLOBS_KEY))
    max_file_size = _bounded_positive_int(
        await get_system_config_value(db, AGENT_SESSION_WORKSPACE_SYNC_MAX_FILE_SIZE_BYTES_KEY),
        default=0,
        maximum=_MAX_FILE_SIZE_LIMIT_BYTES,
    )
    max_file_count = _bounded_positive_int(
        await get_system_config_value(db, AGENT_SESSION_WORKSPACE_SYNC_MAX_FILE_COUNT_KEY),
        default=DEFAULT_SYNC_MAX_FILE_COUNT,
        maximum=_MAX_FILE_COUNT_LIMIT,
    )
    return WorkspaceSyncPolicy(
        excluded_dirs=DEFAULT_SYNC_EXCLUDED_DIRS | excluded_dirs,
        excluded_globs=DEFAULT_SYNC_EXCLUDED_GLOBS | excluded_globs,
        max_file_size_bytes=max_file_size,
        max_file_count=max_file_count or DEFAULT_SYNC_MAX_FILE_COUNT,
    )


async def save_workspace_sync_policy_settings(
    db: AsyncSession,
    *,
    excluded_dirs: str | None = None,
    excluded_globs: str | None = None,
    max_file_size_bytes: int | None = None,
    max_file_count: int | None = None,
) -> None:
    if excluded_dirs is not None:
        await set_system_config_value(
            db,
            key=AGENT_SESSION_WORKSPACE_SYNC_EXCLUDED_DIRS_KEY,
            value=", ".join(sorted(_parse_csv_set(excluded_dirs))) or None,
            description="Additional directory names excluded from session workspace object-storage sync.",
        )
    if excluded_globs is not None:
        await set_system_config_value(
            db,
            key=AGENT_SESSION_WORKSPACE_SYNC_EXCLUDED_GLOBS_KEY,
            value=", ".join(sorted(_parse_csv_set(excluded_globs))) or None,
            description="Additional file glob patterns excluded from session workspace object-storage sync.",
        )
    if max_file_size_bytes is not None:
        max_file_size = _bounded_positive_int(max_file_size_bytes, default=0, maximum=_MAX_FILE_SIZE_LIMIT_BYTES)
        await set_system_config_value(
            db,
            key=AGENT_SESSION_WORKSPACE_SYNC_MAX_FILE_SIZE_BYTES_KEY,
            value=str(max_file_size),
            description=(
                "Maximum single file size in bytes for automatic session workspace sync. Zero disables the cap."
            ),
        )
    if max_file_count is not None:
        bounded_file_count = _bounded_positive_int(
            max_file_count, default=DEFAULT_SYNC_MAX_FILE_COUNT, maximum=_MAX_FILE_COUNT_LIMIT
        )
        await set_system_config_value(
            db,
            key=AGENT_SESSION_WORKSPACE_SYNC_MAX_FILE_COUNT_KEY,
            value=str(bounded_file_count),
            description="Maximum file count scanned during session workspace snapshot/full sync.",
        )


__all__ = ["resolve_workspace_sync_policy", "save_workspace_sync_policy_settings"]
