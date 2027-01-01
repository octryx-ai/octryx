"""External graph inputs come only from the operator's registry and fail closed without echoing it."""

from __future__ import annotations

import copy
import json
import os
from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

from app.services.code_intelligence import graph_external
from app.services.code_intelligence.graph_external import INPUTS_ENV, load_external_inputs

DDL = "CREATE TABLE app.secret_marker (id integer);"
PLAN = {"version": 1, "databases": [{"baseline": ["db/base.sql"]}]}
ENTRY = {
    "config": {
        "version": 1,
        "schemas": [{"source": "base", "anchor": "db/base.sql", "dialect": "postgres"}],
        "profiles": [{"name": "dev", "roots": {"/opt/app": "app"}, "mounts": [], "volumes": {}}],
    },
    "profile": "dev",
    "schemas": {"base": DDL},
    "sql_plan": PLAN,
}
EMPTY = {"config": {"version": 1}, "profile": None, "schemas": {}, "sql_plan": None}


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "checkout"
    root.mkdir()
    return root


@pytest.fixture
def registry(monkeypatch, tmp_path: Path) -> Path:
    path = tmp_path / "secret_marker.json"
    monkeypatch.setenv(INPUTS_ENV, str(path))
    return path


def document(**repositories) -> str:
    return json.dumps({"version": 1, "repositories": repositories})


def entry(**fields) -> dict:
    return {**copy.deepcopy(ENTRY), **fields}


def assert_rejected(repo: Path, repository_id: str = "one") -> None:
    with pytest.raises(ValueError) as caught:
        load_external_inputs(repository_id, repo)
    error = caught.value
    assert type(error) is ValueError
    assert error.__cause__ is None
    assert error.__context__ is None
    assert "secret_marker" not in str(error)
    assert str(repo.parent) not in str(error)


def test_absent_setting_means_no_inputs(monkeypatch, repo):
    monkeypatch.delenv(INPUTS_ENV, raising=False)
    assert load_external_inputs("one", repo) is None


def test_selected_entry_is_loaded(registry, repo):
    registry.write_text(document(one=ENTRY, two=EMPTY))
    inputs = load_external_inputs("one", repo)
    assert [item.source for item in inputs.config.schemas] == ["base"]
    assert inputs.profile == "dev"
    assert inputs.schemas == {"base": DDL}
    assert json.loads(inputs.sql_plan) == PLAN
    assert len(inputs.digest) == 64
    assert set(inputs.digest) <= set("0123456789abcdef")


def test_inputs_are_immutable_and_hidden_from_repr(registry, repo):
    registry.write_text(document(one=ENTRY))
    inputs = load_external_inputs("one", repo)
    with pytest.raises(FrozenInstanceError):
        inputs.profile = None
    with pytest.raises(TypeError):
        inputs.schemas["base"] = ""
    assert "secret_marker" not in repr(inputs)


def test_optional_values_may_be_null(registry, repo):
    registry.write_text(document(one=EMPTY))
    inputs = load_external_inputs("one", repo)
    assert (inputs.profile, dict(inputs.schemas), inputs.sql_plan) == (None, {}, None)


@pytest.mark.parametrize("repository_id", ["On", "ONE", "one ", "", "one/two"])
def test_only_the_exact_id_selects_an_entry(registry, repo, repository_id):
    registry.write_text(document(one=ENTRY))
    assert load_external_inputs(repository_id, repo) is None


def test_sql_plan_text_is_kept(registry, repo):
    text = json.dumps(PLAN, indent=2)
    registry.write_text(document(one=entry(sql_plan=text)))
    assert load_external_inputs("one", repo).sql_plan == text


def test_digest_depends_only_on_the_selected_entry(registry, repo):
    registry.write_text(document(one=ENTRY))
    digest = load_external_inputs("one", repo).digest
    reordered = dict(reversed(ENTRY.items()))
    registry.write_text(json.dumps({"repositories": {"two": EMPTY, "one": reordered}, "version": 1}, indent=2))
    assert load_external_inputs("one", repo).digest == digest
    registry.write_text(document(one=entry(schemas={"base": DDL + " "})))
    assert load_external_inputs("one", repo).digest != digest


@pytest.mark.parametrize(
    "text",
    [
        "",
        "{",
        "[]",
        "null",
        "[" * 200_000,
        '{"version":1}',
        '{"version":true,"repositories":{}}',
        '{"version":2,"repositories":{}}',
        '{"version":1,"repositories":[]}',
        '{"version":1,"repositories":{},"secret_marker":1}',
        '{"version":1,"version":1,"repositories":{}}',
        '{"version":1,"repositories":{"secret_marker":null}}',
        document(one=ENTRY).replace('"base": "CREATE', '"base": "", "base": "CREATE'),
        document(one=EMPTY).replace('"sql_plan": null', '"sql_plan": {"a": NaN}'),
        document(one=EMPTY).replace('"sql_plan": null', '"sql_plan": {"a": 1e999}'),
    ],
)
def test_malformed_documents_are_rejected(registry, repo, text):
    registry.write_text(text)
    assert_rejected(repo)


@pytest.mark.parametrize(
    "fields",
    [
        {"secret_marker": 1},
        {"config": None},
        {"config": "secret_marker.json"},
        {"config": {"version": 1, "secret_marker": 1}},
        {"profile": 1},
        {"profile": "secret_marker"},
        {"profile": None},
        {"schemas": None},
        {"schemas": {}},
        {"schemas": {"BASE": DDL}},
        {"schemas": {"base": DDL, "secret_marker": DDL}},
        {"schemas": {"base": 1}},
        {"sql_plan": []},
        {"sql_plan": False},
        {"sql_plan": "secret_marker.json"},
        {"sql_plan": "[]"},
        {"sql_plan": '{"version":1,"version":1}'},
    ],
)
def test_invalid_entries_are_rejected(registry, repo, fields):
    registry.write_text(document(one=entry(**fields)))
    assert_rejected(repo)


@pytest.mark.parametrize("key", sorted(ENTRY))
def test_every_key_is_required(registry, repo, key):
    registry.write_text(document(one={name: value for name, value in ENTRY.items() if name != key}))
    assert_rejected(repo)


def test_a_misshapen_entry_rejects_the_whole_registry(registry, repo):
    registry.write_text(document(one=ENTRY, two={}))
    assert_rejected(repo)


def test_invalid_utf8_is_rejected(registry, repo):
    registry.write_bytes(document(one=ENTRY).encode() + b"\xff")
    assert_rejected(repo)


def test_size_limit_is_inclusive(monkeypatch, registry, repo):
    assert graph_external.MAX_REGISTRY_BYTES == 64 * 1024 * 1024
    data = document(one=ENTRY).encode()
    registry.write_bytes(data)
    monkeypatch.setattr(graph_external, "MAX_REGISTRY_BYTES", len(data))
    assert load_external_inputs("one", repo) is not None
    monkeypatch.setattr(graph_external, "MAX_REGISTRY_BYTES", len(data) - 1)
    assert_rejected(repo)


def test_missing_file_is_rejected(registry, repo):
    assert_rejected(repo)


def test_directory_is_rejected(registry, repo):
    registry.mkdir()
    assert_rejected(repo)


def test_fifo_is_rejected_without_blocking(registry, repo):
    os.mkfifo(registry)
    assert_rejected(repo)


def test_symlink_is_rejected(registry, repo, tmp_path):
    target = tmp_path / "target.json"
    target.write_text(document(one=ENTRY))
    registry.symlink_to(target)
    assert_rejected(repo)


@pytest.mark.parametrize("value", ["", "secret_marker.json"])
def test_setting_must_be_an_absolute_path(monkeypatch, registry, repo, tmp_path, value):
    registry.write_text(document(one=ENTRY))
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv(INPUTS_ENV, value)
    assert_rejected(repo)


def test_file_inside_the_checkout_is_rejected(monkeypatch, repo, tmp_path):
    path = repo / "config" / "secret_marker.json"
    path.parent.mkdir()
    path.write_text(document(one=ENTRY))
    alias = tmp_path / "alias"
    alias.symlink_to(path.parent, target_is_directory=True)
    for candidate in (path, alias / path.name):
        monkeypatch.setenv(INPUTS_ENV, str(candidate))
        assert_rejected(repo)


def test_path_leading_through_the_checkout_is_rejected(monkeypatch, repo, tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret_marker.json").write_text(document(one=ENTRY))
    (repo / "link").symlink_to(outside, target_is_directory=True)
    monkeypatch.setenv(INPUTS_ENV, str(repo / "link" / "secret_marker.json"))
    assert_rejected(repo)
