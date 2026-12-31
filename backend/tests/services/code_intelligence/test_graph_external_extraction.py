"""Explicit external inputs reach the graph, and anything incomplete or ambiguous stops extraction."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path

import pytest
from octryx_code_intelligence import ExternalConfig, load_external_config
from octryx_code_intelligence.sql_manifest import SQL_PLAN_PATH

from app.services.code_intelligence import graph as graph_module
from app.services.code_intelligence import graph_extractor

ANCHOR = "mssql/one.sql"
VIRTUAL = "_external_sql/sqlserver/base.sql"
DDL = "CREATE TABLE item(id int, label varchar(10) DEFAULT 'marker');"
DIGEST = "a" * 64
FILES = {
    ANCHOR: "CREATE INDEX ix ON item(label);",
    "app.ini": "load=/srv/settings.json",
    "blue/settings.json": "{}",
    "green/settings.json": "{}",
}
PLAN = json.dumps({"version": 1, "databases": [{"migrations": [ANCHOR]}]})
PROFILES = [
    {"name": name, "roots": {"/srv": name}, "mounts": [], "volumes": {}} for name in ("blue", "green")
]
SCHEMAS = [{"source": "base", "anchor": ANCHOR, "dialect": "sqlserver"}]


@dataclass(frozen=True)
class _Inputs:
    # The fields of the loader's ``ExternalInputs``, so these tests need no host configuration.

    config: ExternalConfig
    profile: str | None = None
    schemas: Mapping[str, str] = field(default_factory=dict)
    sql_plan: str | None = None
    digest: str = DIGEST


def _config(**fields) -> ExternalConfig:
    return load_external_config(json.dumps({"version": 1, **fields}))


FULL = _Inputs(_config(schemas=SCHEMAS, profiles=PROFILES), "blue", {"base": DDL}, PLAN)


def _snapshot(root: Path, files: dict[str, str]) -> dict:
    for path, text in files.items():
        target = root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(text.encode())
    return {"graph_resources": [{"path": path, "size_bytes": len(text.encode())} for path, text in files.items()]}


def _native(root: Path, snapshot: dict, inputs: _Inputs | None) -> dict:
    return graph_extractor.build_native_code_graph_payload(repo_root=root, snapshot=snapshot, external_inputs=inputs)


def _targets(payload: dict, kind: str) -> set[tuple[str, str]]:
    nodes = {node["id"]: node for node in payload["nodes"]}
    return {
        (nodes[edge["target"]]["kind"], nodes[edge["target"]]["path"])
        for edge in payload["edges"]
        if edge["kind"] == kind
    }


def _assert_rejected(root: Path, snapshot: dict, inputs: _Inputs, *, match: str) -> None:
    with pytest.raises(ValueError, match=match) as caught:
        _native(root, snapshot, inputs)
    assert "marker" not in str(caught.value)
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None


@pytest.mark.parametrize("profile", ["blue", "green"])
def test_schema_and_selected_profile_resolve_references(tmp_path: Path, profile) -> None:
    payload = _native(tmp_path, _snapshot(tmp_path, FILES), replace(FULL, profile=profile))

    assert _targets(payload, "indexes") == {("table", VIRTUAL), ("column", VIRTUAL)}
    linked = {
        edge["target"] for edge in payload["edges"]
        if edge["source"] == "file:app.ini" and edge["kind"] == "runtime_reference"
    }
    assert linked == {f"file:{profile}/settings.json"}
    assert payload["resource_diagnostics"]["unresolved_sql_count"] == 0
    assert payload["resource_diagnostics"]["unresolved_runtime_count"] == 0
    assert payload["resource_diagnostics"]["scan_incomplete"] is False


def test_payload_has_only_the_digest_of_the_inputs(tmp_path: Path) -> None:
    snapshot = _snapshot(tmp_path, FILES)
    plain = _native(tmp_path, snapshot, None)
    payload = _native(tmp_path, snapshot, FULL)

    assert payload["external_digest"] == DIGEST
    assert payload.keys() - plain.keys() == {"external_digest"}
    text = json.dumps(payload)
    assert all(value not in text for value in ("marker", "/srv", "external_context", "fingerprint"))


def test_repository_plan_is_used_when_the_host_supplies_none(tmp_path: Path) -> None:
    snapshot = _snapshot(tmp_path, {**FILES, SQL_PLAN_PATH: PLAN})
    payload = _native(tmp_path, snapshot, replace(FULL, sql_plan=None))

    assert _targets(payload, "indexes") == {("table", VIRTUAL), ("column", VIRTUAL)}


def test_host_plan_limits_sql_without_external_schemas(tmp_path: Path) -> None:
    files = {ANCHOR: "CREATE TABLE item(id int);", "mssql/other.sql": "CREATE TABLE other(id int);"}
    payload = _native(tmp_path, _snapshot(tmp_path, files), _Inputs(_config(), sql_plan=PLAN))

    assert {node["path"] for node in payload["nodes"] if node["kind"] == "table"} == {ANCHOR}


def test_profile_works_without_any_sql_plan(tmp_path: Path) -> None:
    files = {path: text for path, text in FILES.items() if path != ANCHOR}
    payload = _native(tmp_path, _snapshot(tmp_path, files), _Inputs(_config(profiles=PROFILES), "green"))

    assert any(edge["target"] == "file:green/settings.json" for edge in payload["edges"])
    assert payload["external_digest"] == DIGEST


@pytest.mark.parametrize("repository_plan", [PLAN, "{"])
def test_host_plan_never_replaces_a_repository_plan(tmp_path: Path, repository_plan) -> None:
    snapshot = _snapshot(tmp_path, {**FILES, SQL_PLAN_PATH: repository_plan})
    _assert_rejected(tmp_path, snapshot, FULL, match="conflicts")


def test_omitted_repository_plan_is_rejected_despite_a_host_plan(tmp_path: Path) -> None:
    snapshot = {**_snapshot(tmp_path, FILES), "graph_sql_plan_omitted": True}
    _assert_rejected(tmp_path, snapshot, FULL, match="SQL plan")


@pytest.mark.parametrize(
    "change",
    [
        pytest.param({"sql_plan": '{"marker":'}, id="plan-not-json"),
        pytest.param({"sql_plan": ""}, id="empty-plan"),
        pytest.param({"sql_plan": PLAN.replace(ANCHOR, "marker.sql")}, id="plan-input-missing"),
        pytest.param({"sql_plan": None}, id="schema-without-plan"),
        pytest.param({"profile": None}, id="no-profile"),
        pytest.param({"profile": "marker"}, id="unknown-profile"),
        pytest.param({"schemas": {}}, id="schema-missing"),
        pytest.param({"schemas": {"base": DDL, "marker": DDL}}, id="schema-unexpected"),
        pytest.param({"schemas": {"base": "-- marker"}}, id="schema-without-table"),
    ],
)
def test_invalid_inputs_are_rejected_without_their_data(tmp_path: Path, change) -> None:
    _assert_rejected(tmp_path, _snapshot(tmp_path, FILES), replace(FULL, **change), match="external inputs")


@pytest.mark.parametrize("cause", ["scan", "changed", "undecodable"])
def test_incomplete_repository_inputs_are_rejected(tmp_path: Path, cause) -> None:
    snapshot = _snapshot(tmp_path, FILES)
    if cause == "scan":
        snapshot["graph_scan_incomplete"] = True
    else:
        (tmp_path / "app.ini").write_bytes(b"marker" if cause == "changed" else b"\xff" * len(FILES["app.ini"]))
    assert _native(tmp_path, snapshot, None)["resource_diagnostics"]["scan_incomplete"] is True
    _assert_rejected(tmp_path, snapshot, FULL, match="complete")


def test_incomplete_sdk_result_is_rejected(monkeypatch, tmp_path: Path) -> None:
    snapshot = _snapshot(tmp_path, FILES)
    monkeypatch.setattr("octryx_code_intelligence.sql_tokens.MAX_STATEMENT_TOKENS", 4)
    _assert_rejected(tmp_path, snapshot, FULL, match="complete")


def test_sdk_error_is_not_exposed(monkeypatch, tmp_path: Path) -> None:
    def _fail(*_args, **_kwargs):
        raise ValueError("marker")

    monkeypatch.setattr(graph_extractor, "external_code_graph", _fail)
    _assert_rejected(tmp_path, _snapshot(tmp_path, FILES), FULL, match="external inputs")


def test_without_external_inputs_the_external_path_is_not_used(monkeypatch, tmp_path: Path) -> None:
    def _fail(*_args, **_kwargs):
        raise AssertionError("external analysis must stay inactive")

    monkeypatch.setattr(graph_extractor, "external_code_graph", _fail)
    snapshot = _snapshot(tmp_path, FILES)
    payload = graph_extractor.build_native_code_graph_payload(repo_root=tmp_path, snapshot=snapshot)

    assert "external_digest" not in payload
    assert payload == _native(tmp_path, snapshot, None)


@pytest.mark.parametrize("active", [False, True])
def test_artifact_builder_passes_the_inputs_on(monkeypatch, tmp_path: Path, active) -> None:
    root, output = tmp_path / "repo", tmp_path / "artifacts"
    output.mkdir()
    monkeypatch.setattr(graph_module, "_code_graph_artifact_dir", lambda _repository_id: output)
    options = {"external_inputs": FULL} if active else {}
    artifact = asyncio.run(
        graph_module._maybe_build_graphify_artifacts(
            repository_id="example", repo_root=root, snapshot=_snapshot(root, FILES), **options
        )
    )

    stored = (output / "graph.json").read_text(encoding="utf-8")
    assert json.loads(stored) == artifact["graph_payload"]
    assert artifact["graph_payload"].get("external_digest") == (DIGEST if active else None)
    assert ("external_digest" in stored) is active
    assert "marker" not in stored
