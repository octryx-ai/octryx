"""Skipped resources mark the scan incomplete, an unknown scan state is never reported as complete."""

from __future__ import annotations

from pathlib import Path

import pytest
from octryx_code_intelligence.resources import MAX_FILE_CHARS

from app.services.code_intelligence import graph_extractor
from app.services.code_intelligence.graph_admin import get_code_graph_admin_status
from app.services.code_intelligence.graph_analytics import get_code_graph_affected
from app.services.code_intelligence.indexing import run_code_index
from app.services.code_intelligence.resource_diagnostics import summarize_resource_diagnostics
from tests.services.code_intelligence.resource_diagnostics_support import _create_repository, _extract, _reported


@pytest.mark.parametrize(
    ("content", "listed", "message"),
    [
        pytest.param(b"token=\xff", 7, "unreadable resource: a.ini", id="not-text"),
        pytest.param(None, 7, "unreadable resource: a.ini", id="missing"),
        pytest.param(b"token=x", 3, "file only, resource size changed: a.ini", id="size-changed"),
        pytest.param(
            b"token=x", MAX_FILE_CHARS + 1, "file only, resource input limit reached: a.ini", id="over-the-limit"
        ),
    ],
)
def test_resources_skipped_by_the_backend_mark_the_scan_incomplete(
    monkeypatch, tmp_path: Path, content, listed, message
) -> None:
    if content is not None:
        (tmp_path / "a.ini").write_bytes(content)
    payload = _extract(
        monkeypatch,
        tmp_path,
        resources=({"path": "a.ini", "size_bytes": listed},),
        warnings=["reported"],
        resource_diagnostics=_reported(warnings=1),
    )

    assert payload["resource_warnings"] == [message, "reported"]
    assert payload["resource_diagnostics"] == _reported(warnings=2, incomplete=True)
    assert "token" not in str(payload)


@pytest.mark.parametrize("incomplete", [False, True])
def test_extractor_scan_state_is_kept_when_every_resource_was_read(monkeypatch, tmp_path: Path, incomplete) -> None:
    (tmp_path / "a.ini").write_bytes(b"enabled=true")
    payload = _extract(
        monkeypatch,
        tmp_path,
        resources=({"path": "a.ini", "size_bytes": 12},),
        resource_diagnostics=_reported(incomplete=incomplete),
    )

    assert payload["resource_warnings"] == []
    assert payload["resource_diagnostics"] == _reported(incomplete=incomplete)


def test_complete_scan_by_the_real_extractor_reports_nothing(tmp_path: Path) -> None:
    (tmp_path / "a.ini").write_bytes(b"enabled=true")
    payload = graph_extractor.build_native_code_graph_payload(
        repo_root=tmp_path, snapshot={"graph_resources": [{"path": "a.ini", "size_bytes": 12}]}
    )

    assert payload["resource_warnings"] == []
    assert payload["resource_diagnostics"] == _reported()


@pytest.mark.parametrize("reported", [None, {},{"warning_count": 0, "warnings_truncated": False}])
def test_missing_scan_state_reads_as_incomplete(reported) -> None:
    assert summarize_resource_diagnostics(reported, []) == (_reported(incomplete=True), [])


def test_warnings_that_are_not_text_are_counted_but_never_returned() -> None:
    warnings = [{"text": "token=x"}, "kept", None, ["token=x"], 7]
    diagnostics, sample = summarize_resource_diagnostics(_reported(warnings=5), warnings)

    assert sample == ["kept"]
    assert diagnostics == _reported(warnings=5, truncated=True)
    assert summarize_resource_diagnostics(diagnostics, sample) == (diagnostics, sample)


@pytest.mark.asyncio
async def test_repository_without_a_run_reports_no_skipped_resources(db, tmp_path: Path) -> None:
    scope, _root = await _create_repository(db, tmp_path)

    status = await get_code_graph_admin_status(db, **scope)

    assert status["status"] == "not_indexed"
    assert status["summary"]["resource_diagnostics"] == _reported()


@pytest.mark.asyncio
@pytest.mark.parametrize("incomplete", [False, True])
async def test_impact_warns_only_when_the_scan_was_incomplete(db, tmp_path: Path, monkeypatch, incomplete) -> None:
    scope, _root = await _create_repository(db, tmp_path)
    build = graph_extractor.code_graph
    outcome = {"warnings": [], "resource_diagnostics": _reported(incomplete=incomplete)}
    monkeypatch.setattr(graph_extractor, "code_graph", lambda *args: {**build(*args), **outcome})
    await run_code_index(db, repository_id=scope["repository_id"], force=True, trigger="test")

    impact = await get_code_graph_affected(db=db, **scope, query="helper", path="src/app.py")

    assert impact["coverage"]["resource_diagnostics"] == _reported(incomplete=incomplete)
    assert ("incomplete_resource_resolution" in impact["warnings"]) is incomplete


def test_snapshot_reports_a_resource_omitted_before_extraction(tmp_path: Path, monkeypatch) -> None:
    from app.services.code_intelligence import indexing_snapshot, storage_search

    monkeypatch.setattr(storage_search, "MAX_FILE_CHARS", 8)
    (tmp_path / "large.ini").write_text("value=unavailable")
    snapshot = indexing_snapshot._build_snapshot(
        tmp_path, capabilities={}, index_backend="local", semantic_backend="disabled",
        structure_backend="disabled", graph_backend="native",
    )
    assert snapshot["graph_resources"] == []
    payload = graph_extractor.build_native_code_graph_payload(repo_root=tmp_path, snapshot=snapshot)
    assert payload["resource_diagnostics"]["scan_incomplete"]
    assert "value=unavailable" not in str(payload)


@pytest.mark.parametrize(
    ("graph_backend", "listed"), [("native", True), ("disabled", False), ("none", False), ("", False)]
)
def test_snapshot_lists_resources_only_for_an_enabled_graph(tmp_path: Path, graph_backend, listed) -> None:
    from app.services.code_intelligence.indexing_snapshot import _build_snapshot

    (tmp_path / "conf").mkdir()
    (tmp_path / "conf" / "a.ini").write_bytes(b"enabled=true")
    snapshot = _build_snapshot(
        tmp_path, capabilities={}, index_backend="local", semantic_backend="disabled",
        structure_backend="disabled", graph_backend=graph_backend,
    )
    expected = [{"path": "conf/a.ini", "language": "resource", "size_bytes": 12}]
    assert snapshot["graph_resources"] == (expected if listed else [])
    assert snapshot["graph_scan_incomplete"] is False


def test_inaccessible_file_does_not_stop_the_scan(tmp_path: Path, monkeypatch) -> None:
    from app.services.code_intelligence.storage_search import _iter_source_files

    blocked, readable = tmp_path / "blocked.sql", tmp_path / "readable.sql"
    blocked.touch()
    readable.touch()
    is_symlink = Path.is_symlink

    def check(path):
        if path == blocked:
            raise PermissionError
        return is_symlink(path)

    monkeypatch.setattr(Path, "is_symlink", check)
    omissions = set()
    assert _iter_source_files(tmp_path, resources_only=True, omissions=omissions) == [readable]
    assert omissions
