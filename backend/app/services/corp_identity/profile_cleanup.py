"""Default-profile bookkeeping and on-disk cleanup after a profile is saved or re-extracted."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ..config_store.values import get_system_config_value, set_system_config_value
from .extracted_cache import EXTRACTED_CACHE_DIR, remove_stale_extracted_caches
from .parsing import profile_root as resolve_profile_root
from .registry import get_corp_identity_profile_detail, load_registry
from .workspace import assigned_profile_ids


async def _activate_profile(db: AsyncSession, profile_id: str, *, corp_identity_root: Path) -> dict[str, Any]:
    await _ensure_default_profile(db, profile_id)
    detail = await get_corp_identity_profile_detail(db, profile_id)
    await _run_corp_identity_cleanup(db, active_profile_id=profile_id, corp_identity_root=corp_identity_root)
    return detail


async def _ensure_default_profile(db: AsyncSession, profile_id: str) -> None:
    default_profile_id = await get_system_config_value(db, "agent.corp_identity_default_profile_id")
    if not default_profile_id:
        await set_system_config_value(
            db,
            key="agent.corp_identity_default_profile_id",
            value=profile_id,
            description="Default corporate identity profile.",
        )


async def _prune_unreferenced_corp_identity_roots(
    db: AsyncSession,
    *,
    corp_identity_root: Path,
) -> None:
    if not corp_identity_root.exists() or not corp_identity_root.is_dir():
        return
    referenced_roots: set[Path] = set()
    for profile in await load_registry(db):
        profile_root_raw = str(profile.get("profile_root") or "").strip()
        if not profile_root_raw:
            continue
        profile_root = Path(profile_root_raw).expanduser().resolve()
        if profile_root.exists() and profile_root.is_dir():
            referenced_roots.add(profile_root)

    resolved_root = corp_identity_root.resolve()
    for child in corp_identity_root.iterdir():
        try:
            resolved_child = child.resolve()
        except OSError:
            continue
        if not child.is_dir() or resolved_child in referenced_roots or resolved_root not in resolved_child.parents:
            continue
        shutil.rmtree(resolved_child, ignore_errors=True)


async def _run_corp_identity_cleanup(
    db: AsyncSession,
    *,
    active_profile_id: str,
    corp_identity_root: Path,
) -> None:
    # Every profile a Workspace uses keeps its extracted assets (the Spec Studio's logo and icons), not only the
    # active one.
    keep = {active_profile_id} | await assigned_profile_ids(db)
    await _prune_unreferenced_corp_identity_roots(db, corp_identity_root=corp_identity_root)
    await remove_stale_extracted_caches(db, corp_identity_root=corp_identity_root, excluded_profile_ids=keep)
    extracted_cache_root = resolve_profile_root(corp_identity_root, active_profile_id) / EXTRACTED_CACHE_DIR
    if extracted_cache_root.exists() and extracted_cache_root.is_dir():
        shutil.rmtree(extracted_cache_root)
