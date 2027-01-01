"""Files excluded for their content leave a count behind, and nothing else."""

import io
import json
import os
import stat
import tarfile
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.models import CodeRepository
from app.models.project.knowledge_code_files import KnowledgeCodeFile
from app.services import protected_backfill, snapshot_graph
from app.services.code_intelligence import protected_structure as protected
from app.services.knowledge.sources.sync import git_rest_scan
from app.services.knowledge.sources.sync.git_config import validate_git_scope
from app.services.knowledge.sources.sync.git_snapshot import OUTCOME_EXCLUDED, SnapshotEntry
from tests.services.code_intelligence.test_snapshot_graph_session import REVISION, _committed_run

BLOCKED = "deploy/app.yaml"
BLOCKED_DATA = b"db:\n  password: hidden-value\n  host: private-host\n"
README = SnapshotEntry("README.md", None, b"public")
HOST = "https://git.example.org/bitbucket"


@pytest.fixture
def storage(tmp_path, monkeypatch):
    directory = tmp_path / "storage"
    directory.mkdir()
    for module in (snapshot_graph, protected, protected_backfill):
        monkeypatch.setattr(module, "repository_storage_dir", lambda _: directory)
    monkeypatch.setattr(git_rest_scan, "scan_snapshot_secrets", lambda _binary, _files: set())
    return directory


@pytest.fixture
def published(storage):
    root = storage / "project" / "repo" / REVISION
    root.mkdir(parents=True)
    protected.write_protected(storage, "repo", REVISION, {BLOCKED: 2})
    return SimpleNamespace(id="repo", project_id="project", provider="knowledge_snapshot", repo_root=str(root))


def _assert_no_content(directory):
    for path in directory.rglob("*"):
        if path.is_file():
            data = path.read_bytes()
            assert not any(text in data for text in (b"hidden-value", b"private-host", b"password", b"host"))


def test_scan_counts_only_content_blocked_config_files(monkeypatch):
    monkeypatch.setattr(git_rest_scan, "scan_snapshot_secrets", lambda _binary, _files: {"found.json"})
    entries = [
        SnapshotEntry(BLOCKED, None, BLOCKED_DATA),
        SnapshotEntry("found.json", None, b'{"a": "b"}'),
        SnapshotEntry("config/secrets.yaml", None, BLOCKED_DATA),
        SnapshotEntry("main.py", None, b"password = 'hidden-value'"),
        SnapshotEntry("globbed.yaml", OUTCOME_EXCLUDED),
        README,
    ]
    result = git_rest_scan.scan("scanner", entries)
    assert [e.structure_count for e in result] == [2, 1, None, None, None, None]
    assert all(e.skip == OUTCOME_EXCLUDED and e.data is None for e in result[:5])
    assert result[5] is README
    assert "hidden-value" not in repr(result)


def test_count_is_private_and_bound_to_the_snapshot(published, storage):
    target = storage / f"protected-{REVISION}.json"
    assert stat.S_IMODE(target.stat().st_mode) == 0o600
    assert json.loads(target.read_text())["files"] == {BLOCKED: 2}
    assert protected.protected_count(published, REVISION, BLOCKED) == 2
    assert protected.protected_count(published, "b" * 40, BLOCKED) is None
    for path in ("other.yaml", "", "../" + BLOCKED, "/" + BLOCKED, "deploy//app.yaml", "deploy\\app.yaml", None):
        assert protected.protected_count(published, REVISION, path) is None
    for field, value in (("id", "other"), ("project_id", "other"), ("provider", "local"), ("repo_root", None)):
        changed = SimpleNamespace(**{**vars(published), field: value})
        assert protected.protected_count(changed, REVISION, BLOCKED) is None


def test_published_file_is_not_protected(published, storage):
    file = storage / "project" / "repo" / REVISION / BLOCKED
    file.parent.mkdir()
    file.symlink_to(storage / "missing")
    assert protected.protected_count(published, REVISION, BLOCKED) is None


@pytest.mark.parametrize("change", [
    {"version": 2}, {"repository": "other"}, {"revision": "b" * 40}, {"files": []}, {"files": {BLOCKED: "2"}},
    {"files": {BLOCKED: True}}, {"files": {BLOCKED: -1}}, {"files": {BLOCKED: 10**9}},
])
def test_untrusted_record_is_refused(published, storage, change):
    target = storage / f"protected-{REVISION}.json"
    target.write_text(json.dumps({**json.loads(target.read_text()), **change}))
    assert protected.protected_count(published, REVISION, BLOCKED) is None


def test_links_pipes_and_broken_records_are_refused(published, storage):
    target = storage / f"protected-{REVISION}.json"
    real = storage / "real.json"
    target.rename(real)
    assert protected.protected_count(published, REVISION, BLOCKED) is None
    target.symlink_to(real)
    assert protected.protected_count(published, REVISION, BLOCKED) is None
    target.unlink()
    os.mkfifo(target)
    assert protected.protected_count(published, REVISION, BLOCKED) is None
    target.unlink()
    for text in ("", "[]", "{", "[" * 100_000):
        target.write_text(text)
        assert protected.protected_count(published, REVISION, BLOCKED) is None


def test_writer_refuses_unsafe_input_and_removes_an_empty_record(published, storage):
    for revision, counts in (("../x", {BLOCKED: 1}), (REVISION, {"../x.yaml": 1}), (REVISION, {BLOCKED: "text"})):
        with pytest.raises(ValueError):
            protected.write_protected(storage, "repo", revision, counts)
    assert protected.protected_count(published, REVISION, BLOCKED) == 2
    protected.write_protected(storage, "repo", REVISION, {})
    assert not list(storage.glob("*protected*"))


async def _published_repository(db, monkeypatch):
    source, run = await _committed_run(db)
    source.scope = {
        **validate_git_scope(repository_url=HOST + "/projects/TEAM/repos/demo", datacenter_base=HOST, ref="main"),
        "head_commit": REVISION,
    }
    repo = CodeRepository(
        project_id=source.project_id, name="source", repo_root="", provider="knowledge_snapshot",
        config_json={"central_source": {"connector_id": source.id}}, graph_backend="native",
    )
    db.add_all([repo, KnowledgeCodeFile(
        project_id=source.project_id, connector_id=source.id, path=README.path, path_digest="c" * 64,
        commit_sha=REVISION, last_seen_commit=REVISION, blob_sha=README.blob_sha, revision_id=run.id,
    )])
    await db.commit()
    entries = git_rest_scan.scan("scanner", [SnapshotEntry(BLOCKED, None, BLOCKED_DATA), README])
    connector = SimpleNamespace(commit=REVISION, graph_entries=entries, graph_histories=AsyncMock(return_value={}))
    indexed = AsyncMock(return_value={"snapshot": {"artifacts": {"code_graph": {"persistence": {"status": "ready"}}}}})
    monkeypatch.setattr(snapshot_graph, "run_code_index", indexed)
    monkeypatch.setattr(snapshot_graph, "external_inputs_changed", AsyncMock(return_value=False))
    assert await snapshot_graph.refresh_snapshot_graph(db, source.id, connector)
    repo.last_index_status = "ready"  # set by the replaced indexer
    await db.commit()
    return source, repo, connector, indexed


@pytest.mark.asyncio
async def test_sync_records_counts_without_publishing_the_file(db, monkeypatch, storage):
    source, repo, connector, indexed = await _published_repository(db, monkeypatch)
    root = storage / source.project_id / repo.id / REVISION
    assert [p.relative_to(root).as_posix() for p in root.rglob("*")] == [README.path]
    assert connector.graph_histories.await_args.args[0] == [README.path]
    assert protected.protected_count(repo, REVISION, BLOCKED) == 2
    _assert_no_content(storage)

    (storage / f"protected-{REVISION}.json").unlink()
    assert not await snapshot_graph.refresh_snapshot_graph(db, source.id, connector)
    assert protected.protected_count(repo, REVISION, BLOCKED) == 2
    indexed.assert_awaited_once()


@pytest.mark.asyncio
async def test_failed_record_keeps_the_graph(db, monkeypatch, storage):
    def fail(*_args):
        raise OSError

    monkeypatch.setattr(snapshot_graph, "write_protected", fail)
    _, repo, _, indexed = await _published_repository(db, monkeypatch)
    indexed.assert_awaited_once()
    assert repo.last_indexed_commit == REVISION
    assert protected.protected_count(repo, REVISION, BLOCKED) is None


def _archive(files, commit=REVISION):
    # The layout of ``git archive --format=tar.gz <commit>``.
    buffer = io.BytesIO()
    headers = {"comment": commit} if commit else {}
    with tarfile.open(fileobj=buffer, mode="w:gz", format=tarfile.PAX_FORMAT, pax_headers=headers) as tar:
        for path, data in files.items():
            member = tarfile.TarInfo(path)
            member.size = len(data)
            tar.addfile(member, io.BytesIO(data))
    return buffer.getvalue()


@pytest.mark.asyncio
async def test_backfill_gives_the_counts_of_a_sync(db, monkeypatch, storage):
    source, repo, _, _ = await _published_repository(db, monkeypatch)
    target = storage / f"protected-{REVISION}.json"
    expected = target.read_bytes()
    target.unlink()
    files = {BLOCKED: BLOCKED_DATA, README.path: README.data}

    async def backfill(archive, binary="scanner"):
        return await protected_backfill.backfill_protected(
            db, repository_id=repo.id, archive=archive, binary=binary
        )

    refused = [
        _archive(files, commit="b" * 40), _archive(files, commit=None), b"", b"not an archive",
        _archive({**files, README.path: b"changed"}), _archive({BLOCKED: BLOCKED_DATA}),
    ]
    for archive in refused:
        with pytest.raises(ValueError):
            await backfill(archive)
    with pytest.raises(ValueError):
        await backfill(_archive(files), binary="")
    assert not target.exists()

    assert await backfill(_archive(files)) == {"revision": REVISION, "protected_files": 1}
    assert target.read_bytes() == expected
    _assert_no_content(storage)

    source.scope = {**source.scope, "head_commit": "b" * 40}
    await db.commit()
    with pytest.raises(ValueError):
        await backfill(_archive(files))
