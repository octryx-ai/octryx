"""The SQL plan and its inputs are read before other resources can use up the shared input limit."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import pytest
from octryx_code_intelligence.sql_manifest import SQL_PLAN_PATH
from octryx_code_intelligence.sql_plan import SqlDatabase, SqlPlan

from app.services.code_intelligence import graph_extractor

ARCHIVE = "archive/dump.sql"
POINTER = "db/current.txt"
PLANNED = {
    POINTER: "base.sql\n",
    "db/base.sql": "CREATE TABLE app.task (id integer);",
    "db/patch.sql": "ALTER TABLE app.task ADD label text;",
    SQL_PLAN_PATH: json.dumps({"version": 1, "databases": [{"pointer": POINTER, "following": ["db/patch.sql"]}]}),
}
# The archive is listed first and the plan last, so reading in list order would starve the plan.
FILES = {ARCHIVE: "-- archived\n" * 100, **PLANNED}
PLANNED_SIZE = sum(len(text) for text in PLANNED.values())
LIMIT_REACHED = "file only, resource input limit reached: "


@pytest.fixture
def opened(monkeypatch, tmp_path: Path) -> Counter[str]:
    # Write the files and count how often each one is opened afterwards.
    for path, text in FILES.items():
        target = tmp_path / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(text.encode())
    counts: Counter[str] = Counter()
    original = Path.open

    def _open(path: Path, *args, **kwargs):
        if path.is_relative_to(tmp_path):
            counts[path.relative_to(tmp_path).as_posix()] += 1
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", _open)
    return counts


def _resources(*omitted: str) -> list[dict]:
    return [{"path": path, "size_bytes": len(text)} for path, text in FILES.items() if path not in omitted]


def _record_graph(monkeypatch) -> list[tuple[tuple, dict]]:
    calls = []

    def _graph(*args, **kwargs):
        calls.append((args, kwargs))
        return {"nodes": [], "edges": [], "unresolved_references": [], "warnings": [], "resource_diagnostics": None}

    monkeypatch.setattr(graph_extractor, "code_graph", _graph)
    return calls


def _native(root: Path, resources: list[dict]) -> dict:
    return graph_extractor.build_native_code_graph_payload(repo_root=root, snapshot={"graph_resources": resources})


def test_unplanned_archive_does_not_starve_the_plan(monkeypatch, tmp_path: Path, opened) -> None:
    monkeypatch.setattr(graph_extractor, "MAX_TOTAL_CHARS", PLANNED_SIZE)
    calls = _record_graph(monkeypatch)
    payload = _native(tmp_path, _resources())

    [((_files, _sources, resources, texts), options)] = calls
    assert options["sql_plan"] == SqlPlan((SqlDatabase(migrations=("db/base.sql", "db/patch.sql")),))
    assert texts == {**PLANNED, ARCHIVE: ""}
    assert list(texts) == [item["path"] for item in resources] == list(FILES)
    assert payload["resource_warnings"] == [LIMIT_REACHED + ARCHIVE]
    assert payload["resource_diagnostics"]["scan_incomplete"] is True
    assert opened == dict.fromkeys(PLANNED, 1)


def test_every_resource_is_opened_once_within_the_limit(tmp_path: Path, opened) -> None:
    texts, warnings, plan = graph_extractor._read_resources(tmp_path, _resources())

    assert list(texts.items()) == list(FILES.items())
    assert not warnings and plan is not None
    assert plan.databases[0].migrations == ("db/base.sql", "db/patch.sql")
    assert opened == dict.fromkeys(FILES, 1)


@pytest.mark.parametrize("missing_chars", [1, PLANNED_SIZE - len(PLANNED[SQL_PLAN_PATH]), PLANNED_SIZE])
def test_planned_input_above_the_total_limit_is_rejected(monkeypatch, tmp_path: Path, opened, missing_chars) -> None:
    monkeypatch.setattr(graph_extractor, "MAX_TOTAL_CHARS", PLANNED_SIZE - missing_chars)
    calls = _record_graph(monkeypatch)

    with pytest.raises(ValueError, match="SQL plan") as caught:
        _native(tmp_path, _resources())
    assert calls == []
    assert "db/" not in str(caught.value)
    assert max(opened.values(), default=0) <= 1


@pytest.mark.parametrize("unlisted", [POINTER, "db/base.sql", "db/patch.sql"])
def test_planned_input_that_is_not_listed_is_never_opened(monkeypatch, tmp_path: Path, opened, unlisted) -> None:
    calls = _record_graph(monkeypatch)

    with pytest.raises(ValueError, match="SQL plan"):
        _native(tmp_path, _resources(unlisted))
    assert calls == []
    assert unlisted not in opened


def test_planned_input_replaced_by_a_symlink_is_never_followed(monkeypatch, tmp_path: Path, opened) -> None:
    base = tmp_path / "db/base.sql"
    base.unlink()
    base.symlink_to(tmp_path / ARCHIVE)
    calls = _record_graph(monkeypatch)

    with pytest.raises(ValueError, match="SQL plan"):
        _native(tmp_path, _resources())
    assert calls == []
    assert "db/base.sql" not in opened


def test_without_a_plan_the_limit_applies_in_list_order(monkeypatch, tmp_path: Path, opened) -> None:
    monkeypatch.setattr(graph_extractor, "MAX_TOTAL_CHARS", len(FILES[ARCHIVE]))
    rest = [path for path in PLANNED if path != SQL_PLAN_PATH]
    texts, warnings, plan = graph_extractor._read_resources(tmp_path, _resources(SQL_PLAN_PATH))

    assert texts == {ARCHIVE: FILES[ARCHIVE], **dict.fromkeys(rest, "")}
    assert warnings == [LIMIT_REACHED + path for path in rest]
    assert plan is None
    assert opened == {ARCHIVE: 1}
