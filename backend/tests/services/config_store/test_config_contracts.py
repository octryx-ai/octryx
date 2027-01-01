"""The pure configuration contracts: defaults, bounds and normalization without a database."""

from __future__ import annotations

import pytest

from app.services.config_contracts import office_templates
from app.services.config_contracts.bounds import bounded_float, bounded_int
from app.services.config_contracts.seat_generation import shown_value
from app.services.config_contracts.session_workspace import (
    normalize_workspace_storage_backend,
    normalize_workspace_storage_prefix,
)
from app.services.config_contracts.task_models import decode_task_models


@pytest.mark.parametrize(("raw", "expected"), [("7", 7), (" 99 ", 10), ("-1", 1), ("x", 5), ("", 5), (None, 5)])
def test_bounded_int(raw, expected):
    assert bounded_int(raw, default=5, minimum=1, maximum=10) == expected


@pytest.mark.parametrize(("raw", "expected"), [("0.123456", 0.1235), ("9", 1.0), ("x", 0.5), (None, 0.5)])
def test_bounded_float(raw, expected):
    assert bounded_float(raw, default=0.5, minimum=-1.0, maximum=1.0) == expected


@pytest.mark.parametrize(("raw", "allowed"), [(None, True), ("true", True), (" TRUE ", True), ("false", False), ("", False),
                                              ("maybe", False)])
def test_only_unset_or_true_allows_seat_generation(raw, allowed):
    assert shown_value(raw) is allowed


@pytest.mark.parametrize("raw", [None, "", "not json", "[]", '{"unknown": "a"}', '{"summarize": ""}', '{"summarize": 3}'])
def test_unusable_task_models_are_left_out(raw):
    assert decode_task_models(raw) == {}


def test_a_known_task_keeps_its_model():
    assert decode_task_models('{"summarize": "p/m", "unknown": "x"}') == {"summarize": "p/m"}


@pytest.mark.parametrize(("raw", "expected"), [(None, "disabled"), (" S3 ", "s3"), ("filesystem", "filesystem"),
                                               ("ftp", "disabled")])
def test_an_unknown_storage_backend_is_disabled(raw, expected):
    assert normalize_workspace_storage_backend(raw) == expected


@pytest.mark.parametrize(("raw", "expected"), [(None, ""), ("//", ""), ("a\\b/", "a/b"), ("a//b", "a/b")])
def test_a_storage_prefix_is_a_relative_posix_path(raw, expected):
    assert normalize_workspace_storage_prefix(raw) == expected


@pytest.mark.parametrize("raw", ["/etc", "../up", "a/../b"])
def test_a_storage_prefix_cannot_leave_the_storage_root(raw):
    with pytest.raises(ValueError):
        normalize_workspace_storage_prefix(raw)


def test_a_later_library_replaces_the_same_template_key(tmp_path, monkeypatch):
    monkeypatch.setattr(office_templates, "OFFICE_TEMPLATE_BUILTIN_ROOT", tmp_path / "none")
    first = [{"key": "deck", "path": "/a/deck.potx"}, {"key": "sheet", "path": "/a/sheet.xltx"}]

    merged = office_templates.merge_office_template_libraries(first, [{"key": "deck", "path": "/b/deck.potx"}], "bad")

    assert [(item["key"], item["path"]) for item in merged] == [("deck", "/b/deck.potx"), ("sheet", "/a/sheet.xltx")]


def test_a_built_in_template_fills_only_a_missing_default(tmp_path, monkeypatch):
    monkeypatch.setattr(office_templates, "OFFICE_TEMPLATE_BUILTIN_ROOT", tmp_path)
    (tmp_path / "brand-ai").mkdir()
    for name in ("Brand.potx", "Brand.dotx"):
        (tmp_path / "brand-ai" / name).write_bytes(b"stub")

    merged = office_templates.merge_office_template_libraries([{"key": "own", "path": "/a/own.potx", "is_default": True}])

    assert [item["key"] for item in merged if item["is_default"]] == ["own", "brand-ai-docx"]


def test_the_built_in_root_is_the_backend_template_folder():
    root = office_templates.OFFICE_TEMPLATE_BUILTIN_ROOT

    assert root.parts[-2:] == (".octryx", "template")
    assert (root.parents[1] / "app" / "services").is_dir()
