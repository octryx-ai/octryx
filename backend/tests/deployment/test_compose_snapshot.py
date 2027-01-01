import hashlib
import importlib.util
import json
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "compose_snapshot.py"
spec = importlib.util.spec_from_file_location("compose_snapshot", SCRIPT)
snapshot = importlib.util.module_from_spec(spec)
spec.loader.exec_module(snapshot)


@pytest.fixture
def archive(tmp_path):
    hashes = {}
    for key in snapshot.REQUIRED:
        content = key.encode()
        (tmp_path / f"{key}.tar").write_bytes(content)
        hashes[key] = hashlib.sha256(content).hexdigest()
    manifest = {"version": 1, "source": "original", "postgres_image": "sha256:" + "a" * 64, "sha256": hashes}
    (tmp_path / "manifest.json").write_text(json.dumps(manifest))
    return tmp_path


def test_corruption_is_rejected_before_touching_docker(archive, monkeypatch):
    monkeypatch.setattr(snapshot, "docker", lambda *args: pytest.fail("called Docker"))
    (archive / "postgres_data.tar").write_bytes(b"")
    with pytest.raises(ValueError, match="verification failed"):
        snapshot.restore("new", archive)


@pytest.mark.parametrize("key", ["secrets", "app_uploads", "object_store_data", "runner_join", "postgres_data"])
def test_missing_volume_in_manifest_is_refused(archive, key):
    path = archive / "manifest.json"
    data = json.loads(path.read_text())
    del data["sha256"][key]
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="Missing"):
        snapshot.verify(archive)


def test_restore_cannot_write_back_to_the_source(archive, monkeypatch):
    monkeypatch.setattr(snapshot, "docker", lambda *args: pytest.fail("called Docker"))
    with pytest.raises(ValueError, match="unused project"):
        snapshot.restore("original", archive)


def test_volume_collision_outside_compose_is_refused(archive, monkeypatch):
    monkeypatch.setattr(snapshot, "volumes", lambda project: {})
    monkeypatch.setattr(snapshot, "docker", lambda *args: "target_app_data" if args[0] == "volume" else "")
    with pytest.raises(ValueError, match="already exists"):
        snapshot.restore("target", archive)


def test_no_backup_of_a_running_mount(monkeypatch):
    monkeypatch.setattr(snapshot, "docker", lambda *args: "running" if "volume=important" in args else "")
    with pytest.raises(ValueError, match="still mounted"):
        snapshot.stopped("old", ["important"])


def test_a_racing_volume_create_cannot_overwrite_existing_data(archive, monkeypatch):
    monkeypatch.setattr(snapshot, "volumes", lambda project: {})
    monkeypatch.setattr(snapshot, "docker", lambda *args: "another owner" if "inspect" in args else "")
    monkeypatch.setattr(snapshot, "transfer", lambda *a, **kw: pytest.fail("would overwrite data"))
    with pytest.raises(ValueError, match="ownership"):
        snapshot.restore("other", archive)


@pytest.mark.parametrize("status,code", [("created", 0), ("exited", 137), ("running", 0)])
def test_only_clean_database_shutdown_is_accepted(monkeypatch, status, code):
    def inspect(*args):
        return "db" if args[0] == "ps" else json.dumps({"Status": status, "ExitCode": code})

    monkeypatch.setattr(snapshot, "docker", inspect)
    with pytest.raises(ValueError, match="shut down cleanly"):
        snapshot.postgres_image("original")


def test_stale_volume_with_different_active_database_mount_is_refused(monkeypatch):
    def inspect(*args):
        if args[0] == "ps":
            return "db"
        if ".State" in args[2]:
            return json.dumps({"Status": "exited", "ExitCode": 0})
        return json.dumps([
            {"Destination": "/var/lib/postgresql/data", "Name": "external"},
            {"Destination": "/run/octryx-secrets", "Name": "original_secrets"},
        ])

    monkeypatch.setattr(snapshot, "docker", inspect)
    with pytest.raises(ValueError, match="mounts"):
        snapshot.postgres_image("original")
