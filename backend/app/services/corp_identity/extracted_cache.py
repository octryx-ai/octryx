"""The extraction caches of the corporate identity store: which are stale, and removing them."""

from __future__ import annotations

import shutil
from collections.abc import Collection
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ..config_contracts.bounds import bounded_int
from ..config_store.values import get_system_config_value
from .registry import load_registry
from .storage import describe_profile_storage_lifecycle

EXTRACTED_CACHE_DIR = "_extracted"
EXTRACTED_CACHE_MIN_AGE_HOURS_KEY = "agent.disk_hygiene.corp_identity_cache_min_age_hours"
DEFAULT_EXTRACTED_CACHE_MIN_AGE_HOURS = 24
_MAX_EXTRACTED_CACHE_MIN_AGE_HOURS = 24 * 30


async def get_disk_hygiene_corp_identity_cache_min_age_hours(db: AsyncSession) -> int:
    return bounded_int(
        await get_system_config_value(db, EXTRACTED_CACHE_MIN_AGE_HOURS_KEY),
        default=DEFAULT_EXTRACTED_CACHE_MIN_AGE_HOURS,
        minimum=1,
        maximum=_MAX_EXTRACTED_CACHE_MIN_AGE_HOURS,
    )


def _age_hours(path: Path, *, now: datetime) -> float:
    try:
        modified_at = datetime.fromtimestamp(path.stat().st_mtime, tz=UTC)
    except OSError:
        return 0.0
    return max(0.0, (now - modified_at).total_seconds() / 3600.0)


def _rebuildable_cache(profile: dict[str, Any], root: Path) -> Path | None:
    lifecycle = describe_profile_storage_lifecycle(profile)
    if not lifecycle["reextract_supported"]:
        return None
    entry = next((item for item in lifecycle["rebuildable"] if item["kind"] == "extracted_cache"), None)
    if entry is None:
        return None
    # The registry is stored data: a path outside the store is never a cache of ours, whatever a record says.
    path = Path(entry["path"]).resolve()
    if path.name != EXTRACTED_CACHE_DIR or root not in path.parents or not path.is_dir():
        return None
    return path


async def find_stale_extracted_caches(
    db: AsyncSession,
    *,
    corp_identity_root: Path,
    min_age_hours: int,
    now: datetime | None = None,
    excluded_profile_ids: Collection[str] = (),
) -> list[Path]:
    root = corp_identity_root.expanduser().resolve()
    current_time = now or datetime.now(UTC)
    found: set[Path] = set()
    for profile in await load_registry(db):
        if str(profile.get("id") or "").strip() in excluded_profile_ids:
            continue
        path = _rebuildable_cache(profile, root)
        if path is not None and _age_hours(path, now=current_time) >= min_age_hours:
            found.add(path)
    return sorted(found, key=str)


async def remove_stale_extracted_caches(
    db: AsyncSession, *, corp_identity_root: Path, excluded_profile_ids: Collection[str] = ()
) -> list[Path]:
    stale = await find_stale_extracted_caches(
        db,
        corp_identity_root=corp_identity_root,
        min_age_hours=await get_disk_hygiene_corp_identity_cache_min_age_hours(db),
        excluded_profile_ids=excluded_profile_ids,
    )
    for path in stale:
        shutil.rmtree(path)
    return stale


__all__ = [
    "DEFAULT_EXTRACTED_CACHE_MIN_AGE_HOURS",
    "EXTRACTED_CACHE_DIR",
    "EXTRACTED_CACHE_MIN_AGE_HOURS_KEY",
    "find_stale_extracted_caches",
    "get_disk_hygiene_corp_identity_cache_min_age_hours",
    "remove_stale_extracted_caches",
]
