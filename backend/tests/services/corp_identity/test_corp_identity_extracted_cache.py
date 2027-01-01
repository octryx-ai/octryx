"""The corporate identity store removes its own stale extraction caches, on real files and the real registry."""

from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from app.services import corp_identity_service
from app.services.config_store.values import set_system_config_value
from app.services.corp_identity import storage, uploads
from app.services.corp_identity.extracted_cache import (
    EXTRACTED_CACHE_MIN_AGE_HOURS_KEY,
    find_stale_extracted_caches,
    remove_stale_extracted_caches,
)
from app.services.corp_identity.profile_cleanup import _run_corp_identity_cleanup
from app.services.corp_identity.registry import save_registry
from app.services.disk_hygiene import collect_backend_disk_hygiene_plan
from tests.support.office_template_support import isolate_corp_identity_root, office_docx_template_bytes


def _profile(root: Path, profile_id: str, *, age_hours: float = 48, source: str = "brand.potx") -> dict:
    profile_root = root / profile_id
    cache = profile_root / "_extracted"
    cache.mkdir(parents=True)
    (cache / "part.xml").write_text("<a/>", encoding="utf-8")
    source_path = profile_root / "source" / source
    source_path.parent.mkdir()
    source_path.write_bytes(b"template")
    stamp = (datetime.now(UTC) - timedelta(hours=age_hours)).timestamp()
    os.utime(cache, (stamp, stamp))
    return {"id": profile_id, "name": profile_id, "profile_root": str(profile_root), "source_path": str(source_path)}


def _cache(record: dict) -> Path:
    return Path(record["profile_root"]) / "_extracted"


@pytest.mark.asyncio
async def test_only_stale_rebuildable_caches_inside_the_store_are_removed(db, tmp_path):
    root = tmp_path / "store"
    stale, fresh, kept = _profile(root, "stale"), _profile(root, "fresh", age_hours=1), _profile(root, "kept")
    word = _profile(root, "word", source="brand.dotx")
    outside = _profile(tmp_path / "elsewhere", "outside")
    orphan = _profile(root, "orphan")
    Path(orphan["source_path"]).unlink()
    await save_registry(db, [stale, fresh, kept, word, outside, orphan])

    removed = await remove_stale_extracted_caches(db, corp_identity_root=root, excluded_profile_ids={"kept"})

    assert removed == [_cache(stale).resolve()]
    assert not _cache(stale).exists() and Path(stale["source_path"]).is_file()
    assert all(_cache(record).is_dir() for record in (fresh, kept, word, outside, orphan))


@pytest.mark.asyncio
async def test_the_configured_retention_decides_what_is_stale(db, tmp_path):
    record = _profile(tmp_path, "house", age_hours=48)
    await save_registry(db, [record])
    await set_system_config_value(db, key=EXTRACTED_CACHE_MIN_AGE_HOURS_KEY, value="72")
    assert await remove_stale_extracted_caches(db, corp_identity_root=tmp_path) == []
    await set_system_config_value(db, key=EXTRACTED_CACHE_MIN_AGE_HOURS_KEY, value="24")
    assert await remove_stale_extracted_caches(db, corp_identity_root=tmp_path) == [_cache(record).resolve()]


@pytest.mark.parametrize(("stored", "hours"), [
    (None, 24), ("", 24), ("nonsense", 24), ("0", 1), ("36", 36), ("100000", 720)])
@pytest.mark.asyncio
async def test_the_disk_hygiene_plan_applies_the_bounded_retention(db, tmp_path, stored, hours):
    await set_system_config_value(db, key=EXTRACTED_CACHE_MIN_AGE_HOURS_KEY, value=stored)
    plan = await collect_backend_disk_hygiene_plan(
        db, corp_identity_root=tmp_path, office_import_root=tmp_path / "imports"
    )
    assert plan["policy"]["corp_identity_cache_min_age_hours"] == hours


@pytest.mark.asyncio
async def test_the_owner_and_the_disk_hygiene_plan_select_the_same_caches(db, tmp_path):
    records = [_profile(tmp_path, "b"), _profile(tmp_path, "a"), _profile(tmp_path, "fresh", age_hours=2)]
    await save_registry(db, records)
    now = datetime.now(UTC)
    found = await find_stale_extracted_caches(db, corp_identity_root=tmp_path, min_age_hours=24, now=now)
    plan = await collect_backend_disk_hygiene_plan(
        db, now=now, corp_identity_root=tmp_path, corp_identity_cache_min_age_hours=24,
        include_office_import_candidates=False,
    )
    assert [str(path) for path in found] == [item["path"] for item in plan["candidates"]]
    assert len(found) == 2


@pytest.mark.asyncio
async def test_cleanup_keeps_the_default_profile_and_clears_the_active_one(db, tmp_path):
    active, default, idle = (_profile(tmp_path, name) for name in ("active", "default", "idle"))
    unreferenced = tmp_path / "unreferenced"
    unreferenced.mkdir()
    await save_registry(db, [active, default, idle])
    await set_system_config_value(db, key="agent.corp_identity_default_profile_id", value="default")

    await _run_corp_identity_cleanup(db, active_profile_id="active", corp_identity_root=tmp_path)

    assert not unreferenced.exists()
    assert _cache(default).is_dir()
    assert not _cache(active).exists() and not _cache(idle).exists()


@pytest.mark.asyncio
async def test_the_streamed_upload_writes_into_the_store_of_the_owner(db, tmp_path, monkeypatch):
    assert corp_identity_service.CORP_IDENTITY_ROOT == storage.CORP_IDENTITY_ROOT
    store = isolate_corp_identity_root(monkeypatch, tmp_path)
    chunks = [office_docx_template_bytes(), b""]
    closed: list[bool] = []

    async def read_chunk(_size: int) -> bytes:
        return chunks.pop(0)

    async def close_file() -> None:
        closed.append(True)

    profile = await uploads.save_uploaded_corp_identity_profile_from_stream(
        db, file_name="house.docx", read_chunk=read_chunk, close_file=close_file
    )

    assert closed == [True]
    assert store in Path(str(profile["profile_root"])).parents
