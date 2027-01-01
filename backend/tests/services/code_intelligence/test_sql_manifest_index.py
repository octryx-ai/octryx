"""A root SQL plan limits SQL analysis, and a plan that cannot be honoured stops extraction."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from octryx_code_intelligence.resources import MAX_FILE_CHARS
from octryx_code_intelligence.sql_manifest import SQL_PLAN_PATH
from octryx_code_intelligence.sql_plan import SqlDatabase, SqlPlan

from app.services.code_intelligence import graph_extractor, storage_search
from app.services.code_intelligence.graph_sync import build_repository_file_manifest
from app.services.code_intelligence.indexing_snapshot import _build_snapshot

BASE = "CREATE TABLE app.task (id integer);"
PATCH = "ALTER TABLE app.task ADD label text;"
FILES = {"db/base.sql": BASE, "db/patch.sql": PATCH, "other/copy.sql": BASE}
PLAN = {"version": 1, "databases": [{"baseline": ["db/base.sql"], "migrations": ["db/patch.sql"]}]}


def _write(root: Path, files: dict[str, str]) -> None:
    for path, text in files.items():
        target = root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")


def _snapshot(root: Path, *, graph_backend: str = "code_graph") -> dict:
    return _build_snapshot(
        root,
        capabilities={},
        index_backend="ripgrep",
        semantic_backend="regex",
        structure_backend="regex",
        graph_backend=graph_backend,
    )


def _native(root: Path, snapshot: dict | None = None) -> dict:
    return graph_extractor.build_native_code_graph_payload(repo_root=root, snapshot=snapshot or _snapshot(root))


def _record_calls(monkeypatch) -> list[tuple[tuple, dict]]:
    calls = []

    def _graph(*args, **kwargs):
        calls.append((args, kwargs))
        return {"nodes": [], "edges": [], "unresolved_references": [], "warnings": [], "resource_diagnostics": None}

    monkeypatch.setattr(graph_extractor, "code_graph", _graph)
    return calls


def _assert_rejected(monkeypatch, root: Path, snapshot: dict | None = None, *, match: str = "SQL plan") -> None:
    calls = _record_calls(monkeypatch)
    with pytest.raises(ValueError, match=match) as caught:
        _native(root, snapshot)
    assert calls == []
    assert "marker" not in str(caught.value)
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None


def test_plan_reaches_the_graph_with_every_file(monkeypatch, tmp_path: Path) -> None:
    _write(tmp_path, {**FILES, SQL_PLAN_PATH: json.dumps(PLAN)})
    calls = _record_calls(monkeypatch)
    _native(tmp_path)

    [((_files, _sources, resources, texts), options)] = calls
    assert options == {
        "sql_plan": SqlPlan((SqlDatabase(("db/base.sql",), ("db/patch.sql",)),)),
        "planned_sql_only": True,
    }
    assert {item["path"] for item in resources} == set(texts) == {*FILES, SQL_PLAN_PATH}


def test_only_planned_sql_is_analysed_by_the_real_extractor(tmp_path: Path) -> None:
    _write(tmp_path, {**FILES, SQL_PLAN_PATH: json.dumps(PLAN)})
    payload = _native(tmp_path)

    kinds = {(node["path"], node["kind"]) for node in payload["nodes"]}
    assert {(path, "file") for path in (*FILES, SQL_PLAN_PATH)} <= kinds
    assert ("db/base.sql", "table") in kinds
    assert ("other/copy.sql", "table") not in kinds
    assert any(edge["kind"] == "alters" and edge["source"] == "file:db/patch.sql" for edge in payload["edges"])


@pytest.mark.parametrize("nested", [False, True])
def test_without_a_root_plan_the_call_is_unchanged(monkeypatch, tmp_path: Path, nested) -> None:
    _write(tmp_path, {**FILES, **({f"nested/{SQL_PLAN_PATH}": "{"} if nested else {})})
    snapshot = _snapshot(tmp_path)
    calls = _record_calls(monkeypatch)
    _native(tmp_path, snapshot)

    assert "graph_sql_plan_omitted" not in snapshot
    assert [options for _args, options in calls] == [{}]


@pytest.mark.parametrize(
    "text",
    [
        pytest.param("", id="empty"),
        pytest.param('{"marker":', id="not-json"),
        pytest.param(json.dumps({**PLAN, "marker": 1}), id="unknown-field"),
        pytest.param(json.dumps({"version": 1, "databases": [{"baseline": ["marker.sql"]}]}), id="missing-input"),
        pytest.param(json.dumps({"version": 1, "databases": [{"baseline": ["../marker.sql"]}]}), id="outside"),
    ],
)
def test_invalid_plan_is_rejected_without_its_data(monkeypatch, tmp_path: Path, text) -> None:
    _write(tmp_path, {**FILES, SQL_PLAN_PATH: text})
    _assert_rejected(monkeypatch, tmp_path)


def test_plan_that_is_not_text_is_rejected(monkeypatch, tmp_path: Path) -> None:
    _write(tmp_path, FILES)
    (tmp_path / SQL_PLAN_PATH).write_bytes(b"marker\xff")
    _assert_rejected(monkeypatch, tmp_path)


@pytest.mark.parametrize("change", ["grown", "removed"])
def test_plan_changed_after_the_snapshot_is_rejected(monkeypatch, tmp_path: Path, change) -> None:
    _write(tmp_path, {**FILES, SQL_PLAN_PATH: json.dumps(PLAN)})
    snapshot = _snapshot(tmp_path)
    plan = tmp_path / SQL_PLAN_PATH
    if change == "grown":
        plan.write_text(json.dumps(PLAN) + " marker")
    else:
        plan.unlink()
    _assert_rejected(monkeypatch, tmp_path, snapshot)


def test_oversized_plan_is_listed_for_staleness_and_rejected(monkeypatch, tmp_path: Path) -> None:
    _write(tmp_path, {**FILES, SQL_PLAN_PATH: json.dumps(PLAN).ljust(MAX_FILE_CHARS + 1)})

    assert SQL_PLAN_PATH in build_repository_file_manifest(tmp_path)
    _assert_rejected(monkeypatch, tmp_path)


def test_plan_above_every_scan_limit_is_flagged_and_rejected(monkeypatch, tmp_path: Path) -> None:
    _write(tmp_path, {**FILES, SQL_PLAN_PATH: json.dumps(PLAN)})
    monkeypatch.setattr(storage_search, "MAX_SQL_CHARS", 60)
    snapshot = _snapshot(tmp_path)

    assert {item["path"] for item in snapshot["graph_resources"]} == set(FILES)
    assert snapshot["graph_sql_plan_omitted"] is True
    _assert_rejected(monkeypatch, tmp_path, snapshot)


@pytest.mark.parametrize("dangling", [False, True])
def test_symlinked_plan_is_never_followed(monkeypatch, tmp_path: Path, dangling) -> None:
    root, outside = tmp_path / "repo", tmp_path / "marker.json"
    _write(root, FILES)
    if not dangling:
        outside.write_text(json.dumps(PLAN))
    (root / SQL_PLAN_PATH).symlink_to(outside)
    snapshot = _snapshot(root)

    assert SQL_PLAN_PATH not in {item["path"] for item in snapshot["graph_resources"]}
    _assert_rejected(monkeypatch, root, snapshot)


def test_plan_replaced_by_a_symlink_after_the_snapshot_is_rejected(monkeypatch, tmp_path: Path) -> None:
    root, outside = tmp_path / "repo", tmp_path / "marker.json"
    _write(root, {**FILES, SQL_PLAN_PATH: json.dumps(PLAN)})
    outside.write_text(json.dumps(PLAN))
    snapshot = _snapshot(root)
    (root / SQL_PLAN_PATH).unlink()
    (root / SQL_PLAN_PATH).symlink_to(outside)
    _assert_rejected(monkeypatch, root, snapshot, match="invalid resource path")


@pytest.mark.parametrize("content", [b"marker\xff", b"changed after the snapshot", None])
def test_planned_sql_that_was_not_read_is_not_treated_as_empty(monkeypatch, tmp_path: Path, content) -> None:
    _write(tmp_path, {**FILES, SQL_PLAN_PATH: json.dumps(PLAN)})
    snapshot = _snapshot(tmp_path)
    base = tmp_path / "db/base.sql"
    if content is None:
        base.unlink()
    else:
        base.write_bytes(content)
    _assert_rejected(monkeypatch, tmp_path, snapshot)


def test_planned_sql_with_undecodable_text_is_rejected(monkeypatch, tmp_path: Path) -> None:
    _write(tmp_path, {**FILES, SQL_PLAN_PATH: json.dumps(PLAN)})
    (tmp_path / "db/base.sql").write_bytes(b"marker\xff")
    _assert_rejected(monkeypatch, tmp_path)


def test_unplanned_unread_sql_only_marks_the_scan_incomplete(monkeypatch, tmp_path: Path) -> None:
    _write(tmp_path, {**FILES, SQL_PLAN_PATH: json.dumps(PLAN)})
    (tmp_path / "other/copy.sql").write_bytes(b"\xff")
    calls = _record_calls(monkeypatch)
    payload = _native(tmp_path)

    assert calls[0][1]["planned_sql_only"] is True
    assert payload["resource_warnings"] == ["unreadable resource: other/copy.sql"]


def test_plan_error_from_the_graph_does_not_name_paths(monkeypatch, tmp_path: Path) -> None:
    _write(tmp_path, {**FILES, SQL_PLAN_PATH: json.dumps(PLAN)})

    def _fail(*_args, **_kwargs):
        raise ValueError("missing or non-text file: marker.sql")

    monkeypatch.setattr(graph_extractor, "code_graph", _fail)
    with pytest.raises(ValueError, match="SQL plan") as caught:
        _native(tmp_path)
    assert "marker" not in str(caught.value)
    assert caught.value.__context__ is None


def test_disabled_graph_ignores_the_plan(tmp_path: Path) -> None:
    (tmp_path / SQL_PLAN_PATH).symlink_to(tmp_path / "missing.json")
    snapshot = _snapshot(tmp_path, graph_backend="disabled")

    assert snapshot["graph_resources"] == []
    assert "graph_sql_plan_omitted" not in snapshot


def test_pointer_change_updates_the_manifest_and_selected_sql(tmp_path: Path) -> None:
    pointer = "db/current.sql"
    plan = {"version": 1, "databases": [{"baseline": ["db/base.sql"], "pointer": pointer}]}
    _write(tmp_path, {**FILES, SQL_PLAN_PATH: json.dumps(plan), pointer: "patch.sql",
                      "db/other.sql": "ALTER TABLE app.task ADD other text;"})
    before = build_repository_file_manifest(tmp_path)
    def columns():
        return {node["label"] for node in _native(tmp_path)["nodes"] if node["kind"] == "column"}

    assert columns() == {"id", "label"}
    (tmp_path / pointer).write_text("other.sql", encoding="utf-8")
    after = build_repository_file_manifest(tmp_path)
    assert before[pointer]["file_hash"] != after[pointer]["file_hash"]
    assert columns() == {"id", "other"}
