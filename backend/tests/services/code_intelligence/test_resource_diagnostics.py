"""Unresolved resource references are counted once and their warnings stay a marked, bounded sample."""

from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy import func, select

from app.models import CodeGraphRun, CodeGraphUnresolvedReference
from app.services.code_intelligence import graph_extractor
from app.services.code_intelligence.graph_admin import get_code_graph_admin_status
from app.services.code_intelligence.graph_analytics import get_code_graph_affected, get_code_graph_stats
from app.services.code_intelligence.graph_persist import CodeGraphArtifactError, _persist_code_graph_artifacts
from app.services.code_intelligence.graph_queries import get_code_graph_status
from app.services.code_intelligence.indexing import run_code_index
from app.services.code_intelligence.resource_diagnostics import summarize_resource_diagnostics
from tests.services.code_intelligence.resource_diagnostics_support import _create_repository, _extract, _reported

_UNRESOLVED_ROW = {"source_path": "a.py", "symbol_text": "missing", "reference_kind": "call", "line": 1}


async def _persist(db, repository_id: str, root: Path, payload: dict) -> CodeGraphRun:
    result = await _persist_code_graph_artifacts(
        db=db,
        repository_id=repository_id,
        repo_root=root,
        snapshot={"files": []},
        artifact={"graph_payload": {"nodes": [], "edges": [], **payload}},
        graph_trigger="test",
    )
    return await db.get(CodeGraphRun, result["graph_run_id"])


async def _stored_unresolved(db, run_id: str) -> int:
    row = CodeGraphUnresolvedReference
    return await db.scalar(select(func.count(row.id)).where(row.run_id == run_id))


def test_extraction_adds_resource_counts_and_keeps_rows(monkeypatch, tmp_path: Path) -> None:
    payload = _extract(
        monkeypatch,
        tmp_path,
        unresolved_references=[_UNRESOLVED_ROW],
        warnings=["sql", "runtime"],
        resource_diagnostics=_reported(sql=3, runtime=2, warnings=2),
    )

    assert payload["unresolved_references"] == [_UNRESOLVED_ROW]
    assert payload["unresolved_reference_count"] == 6
    assert payload["resource_diagnostics"] == _reported(sql=3, runtime=2, warnings=2)
    assert payload["resource_warnings"] == ["sql", "runtime"]


def test_extractor_without_diagnostics_never_reads_counts_from_text(monkeypatch, tmp_path: Path) -> None:
    payload = _extract(
        monkeypatch,
        tmp_path,
        unresolved_references=[_UNRESOLVED_ROW],
        warnings=["7 runtime paths unresolved or ambiguous"],
    )

    assert payload["unresolved_reference_count"] == 1
    assert payload["resource_diagnostics"] == _reported(warnings=1, incomplete=True)


@pytest.mark.parametrize(
    ("reported", "emitted", "count", "truncated"),
    [
        pytest.param(None, 99, 99, False, id="legacy-below-the-cap"),
        pytest.param(None, 100, 100, True, id="legacy-possibly-clipped"),
        pytest.param(_reported(warnings=100), 100, 100, False, id="reported-exactly-the-cap"),
        pytest.param(None, 101, 101, True, id="cut-by-the-backend"),
        pytest.param(_reported(warnings=250, truncated=True), 100, 250, True, id="cut-by-the-extractor"),
        pytest.param(_reported(warnings=5, truncated=True), 5, 5, True, id="extractor-flag-is-kept"),
        pytest.param(_reported(warnings=9), 4, 9, True, id="messages-missing-from-the-sample"),
    ],
)
def test_warning_sample_is_bounded_and_truncation_is_marked(reported, emitted, count, truncated) -> None:
    diagnostics, sample = summarize_resource_diagnostics(reported, [f"warning {n}" for n in range(emitted)])

    assert len(sample) == min(emitted, 100)
    assert diagnostics["warning_count"] == count
    assert diagnostics["warnings_truncated"] is truncated
    assert summarize_resource_diagnostics(diagnostics, sample) == (diagnostics, sample)


@pytest.mark.parametrize(
    "reported",
    [
        [],
        {"unresolved_sql_count": "3"},
        {"warning_count": -1},
        {"warning_count": True},
        {"warnings_truncated": 1},
        {"scan_incomplete": None},
        {"scan_incomplete": "false"},
    ],
)
def test_malformed_diagnostics_are_refused(reported) -> None:
    with pytest.raises(ValueError, match="resource diagnostics"):
        summarize_resource_diagnostics(reported, [])


@pytest.mark.asyncio
async def test_persisted_count_adds_resources_to_stored_rows_once(db, tmp_path: Path) -> None:
    scope, root = await _create_repository(db, tmp_path)
    run = await _persist(
        db,
        scope["repository_id"],
        root,
        {
            "unresolved_references": [_UNRESOLVED_ROW],
            "unresolved_reference_count": 6,
            "resource_diagnostics": _reported(sql=3, runtime=2, warnings=250, truncated=True),
            "resource_warnings": [f"warning {n}" for n in range(100)],
        },
    )

    assert await _stored_unresolved(db, run.id) == 1
    assert run.unresolved_reference_count == 6
    assert run.run_metadata["unresolved_references"] == 1
    assert run.run_metadata["sync"]["graph_rows_changed"] == 1
    assert run.run_metadata["resource_diagnostics"] == _reported(sql=3, runtime=2, warnings=250, truncated=True)
    assert len(run.run_metadata["resource_warnings"]) == 100


@pytest.mark.asyncio
async def test_legacy_payload_and_legacy_run_stay_readable(db, tmp_path: Path) -> None:
    scope, root = await _create_repository(db, tmp_path)
    run = await _persist(db, scope["repository_id"], root, {"unresolved_references": [_UNRESOLVED_ROW]})
    assert run.unresolved_reference_count == 1
    assert run.run_metadata["resource_diagnostics"] == _reported(incomplete=True)

    for stored, truncated in ((["old warning"], False), (["old warning"] * 100, True)):
        run.run_metadata = {"resource_warnings": stored}
        await db.commit()

        status = await get_code_graph_admin_status(db, **scope)
        expected = _reported(warnings=len(stored), truncated=truncated, incomplete=True)
        assert status["latest_run"]["unresolved_reference_count"] == 1
        assert status["latest_run"]["resource_diagnostics"] == expected
        assert status["resource_warnings"] == stored


@pytest.mark.asyncio
async def test_malformed_diagnostics_keep_the_stored_graph(db, tmp_path: Path) -> None:
    scope, root = await _create_repository(db, tmp_path)
    run = await _persist(db, scope["repository_id"], root, {})

    with pytest.raises(CodeGraphArtifactError):
        await _persist(db, scope["repository_id"], root, {"resource_diagnostics": {"unresolved_sql_count": "3"}})

    status = await get_code_graph_admin_status(db, **scope)
    assert status["latest_run"]["id"] == run.id


@pytest.mark.asyncio
async def test_incremental_rebuild_replaces_counts_in_every_response(db, tmp_path: Path, monkeypatch) -> None:
    scope, root = await _create_repository(db, tmp_path)
    build = graph_extractor.code_graph
    current = {"diagnostics": _reported(sql=4, runtime=3, warnings=1), "warnings": ["unresolved"]}

    def _graph(*args):
        return {**build(*args), "resource_diagnostics": current["diagnostics"], "warnings": current["warnings"]}

    monkeypatch.setattr(graph_extractor, "code_graph", _graph)
    await run_code_index(db, repository_id=scope["repository_id"], force=True, trigger="test")
    await _assert_reported_everywhere(db, scope, current, resource_count=7)

    current.update(diagnostics=_reported(sql=1), warnings=[])
    (root / "src" / "extra.py").write_text("def extra() -> str:\n    return 'extra'\n", encoding="utf-8")
    indexed = await run_code_index(db, repository_id=scope["repository_id"], trigger="test")

    artifact = indexed["snapshot"]["artifacts"]["code_graph"]
    assert artifact["persistence"]["sync"]["indexing_mode"] == "incremental"
    assert artifact["resource_diagnostics"] == current["diagnostics"]
    await _assert_reported_everywhere(db, scope, current, resource_count=1)


async def _assert_reported_everywhere(db, scope: dict, current: dict, *, resource_count: int) -> None:
    admin = await get_code_graph_admin_status(db, **scope)
    status = await get_code_graph_status(db=db, **scope)
    stats = await get_code_graph_stats(db=db, **scope)
    impact = await get_code_graph_affected(db=db, **scope, query="helper", path="src/app.py")
    expected = await _stored_unresolved(db, admin["latest_run"]["id"]) + resource_count

    assert {
        admin["latest_run"]["unresolved_reference_count"],
        admin["summary"]["unresolved_reference_count"],
        admin["metrics"]["latest_unresolved_reference_count"],
        status["latest_run"]["unresolved_reference_count"],
        stats["stats"]["unresolved_reference_count"],
        impact["coverage"]["unresolved_references"],
    } == {expected}
    for owner in (admin["latest_run"], admin["summary"], status["latest_run"], stats, impact["coverage"]):
        assert owner["resource_diagnostics"] == current["diagnostics"]
    assert admin["resource_warnings"] == current["warnings"]
    assert "incomplete_resource_resolution" in impact["warnings"]
