"""Profile operations use the public registry and parsing contracts, not private names of the service facade."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.services import corp_identity_service
from app.services.corp_identity import profile_cleanup
from tests.guards._import_graph import index_sources
from tests.guards._private_imports import private_references

PACKAGE = "app.services.corp_identity"


@pytest.mark.parametrize("name", ["profile_cleanup", "profile_examples", "profile_merge", "profile_upload", "uploads"])
def test_profile_operations_do_not_reach_into_private_facade_names(name):
    facade = Path(corp_identity_service.__file__)
    files = [facade, *facade.with_name("corp_identity").glob("*.py")]
    index = index_sources({
        path.relative_to(facade.parents[2]).as_posix(): path.read_text(encoding="utf-8") for path in files
    })
    assert private_references(index, f"{PACKAGE}.{name}") == set()


@pytest.mark.asyncio
async def test_cleanup_removes_the_extracted_cache_of_the_root_it_was_given(db, tmp_path, monkeypatch):
    async def prune(_db, **_kwargs):
        return None

    monkeypatch.setattr(profile_cleanup, "_prune_unreferenced_corp_identity_roots", prune)
    given, configured = tmp_path / "given", tmp_path / "configured"
    monkeypatch.setattr(corp_identity_service, "CORP_IDENTITY_ROOT", configured)
    for root in (given, configured):
        (root / "house" / "_extracted").mkdir(parents=True)

    await profile_cleanup._run_corp_identity_cleanup(db, active_profile_id="house", corp_identity_root=given)

    assert not (given / "house" / "_extracted").exists()
    assert (given / "house").is_dir()
    assert (configured / "house" / "_extracted").is_dir()
