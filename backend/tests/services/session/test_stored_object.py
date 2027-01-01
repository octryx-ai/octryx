"""A stored object keeps the backend and location it was saved with, whatever the store is configured to later."""

from __future__ import annotations

import pytest

from app.services.artifact_store import StoredObject
from app.services.artifact_store import service as artifact_service


@pytest.fixture(autouse=True)
def filesystem_store(tmp_path, monkeypatch):
    monkeypatch.setattr(artifact_service.settings, "artifact_store_dir", str(tmp_path))
    monkeypatch.setattr(artifact_service.settings, "artifact_store_backend", "filesystem")
    monkeypatch.setattr(artifact_service.settings, "artifact_store_prefix", "octryx")


@pytest.mark.asyncio
async def test_an_object_outlives_a_change_of_the_configured_backend(tmp_path, monkeypatch):
    stored = StoredObject.at("notes/one.gz")
    await stored.write(b"payload")
    assert (tmp_path / "notes/one.gz").read_bytes() == b"payload"

    monkeypatch.setattr(artifact_service.settings, "artifact_store_backend", "s3")

    assert StoredObject.at("notes/two.gz") == StoredObject("s3", "octryx/notes/two.gz")
    saved = StoredObject(stored.backend, stored.location)
    assert await saved.read() == b"payload"
    await saved.delete()
    assert not (tmp_path / "notes/one.gz").exists()


def test_only_bucket_locations_carry_the_prefix():
    assert StoredObject.at("a/b.gz").location == "a/b.gz"
    assert StoredObject.at("a/b.gz", backend="gcs") == StoredObject("gcs", "octryx/a/b.gz")


@pytest.mark.asyncio
async def test_an_unknown_backend_is_refused_not_read_from_the_filesystem():
    with pytest.raises(RuntimeError, match="Unsupported artifact store backend"):
        await StoredObject("", "a/b.gz").read()
