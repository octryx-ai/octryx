"""The context pack's source setting: ast-grep by default, byte for byte the pre-map pack and no map built; "map"
from config.json or the environment; an unknown value is refused and reported."""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

import pytest

from octryx_claude import context_pack, context_pack_map_cache, context_pack_structure
from octryx_claude.context_pack_facts import SOURCE_ENV, SOURCE_SETTING
from tests.context_pack_cases import EXPECTED, cases, frozen

AST_GREP = Path(sys.executable).parent / "ast-grep"


@pytest.fixture(autouse=True)
def default_source(monkeypatch):
    monkeypatch.delenv(SOURCE_ENV, raising=False)
    monkeypatch.setattr(context_pack_structure, "ast_grep", lambda: str(AST_GREP))


@pytest.fixture(scope="module")
def checkouts(tmp_path_factory) -> list[tuple[str, Path, dict]]:
    return cases(tmp_path_factory.mktemp("cases"))


def _case(checkouts: list[tuple[str, Path, dict]], name: str) -> tuple[Path, dict]:
    return next((root, request) for found, root, request in checkouts if found == name)


def test_by_default_the_pack_is_the_pre_map_pack_and_no_map_is_built(tmp_path, checkouts, monkeypatch):
    def no_map(*_args, **_kwargs):
        raise AssertionError("the default source builds no map")

    monkeypatch.setattr(context_pack_map_cache, "build_map", no_map)
    expected = json.loads(EXPECTED.read_text(encoding="utf-8"))
    assert sorted(expected) == sorted(name for name, _root, _request in checkouts)
    for number, (name, root, request) in enumerate(checkouts):
        text, event = context_pack.build(tmp_path / f"state-{number}", str(root), request)
        assert (text, frozen(event)) == (expected[name]["text"], expected[name]["event"]), name
        assert event["source"] == "ast_grep"
        assert not (tmp_path / f"state-{number}" / context_pack_map_cache.MAP_DIR).exists()


def test_the_map_setting_in_config_gives_the_map_pack(tmp_path, checkouts):
    (tmp_path / "config.json").write_text(json.dumps({SOURCE_SETTING: "map"}))
    root, request = _case(checkouts, "app-tests")
    text, event = context_pack.build(tmp_path, str(root), request)
    assert event["source"] == "code_map" and "- tests/test_items.py::TestReset::test_reset" in text


def test_the_environment_overrides_the_setting(tmp_path, checkouts, monkeypatch):
    (tmp_path / "config.json").write_text(json.dumps({SOURCE_SETTING: "map"}))
    monkeypatch.setenv(SOURCE_ENV, "ast-grep")
    root, request = _case(checkouts, "app-tests")
    assert context_pack.build(tmp_path, str(root), request)[1]["source"] == "ast_grep"


def test_an_unknown_source_is_refused_and_reported(tmp_path, checkouts, caplog):
    (tmp_path / "config.json").write_text(json.dumps({SOURCE_SETTING: "code_map"}))
    root, request = _case(checkouts, "app-tests")
    offer = {"prompt": "Implement it.", "folder": str(root), "workflow_run": "r", "context_pack": request}
    with caplog.at_level(logging.WARNING):
        prompt, event = context_pack.with_context_pack(tmp_path, offer, "s")
    assert prompt == "Implement it."
    assert event == {"kind": "context_pack", "phase": "implement", "error": "setting",
                     "detail": "context_pack_source='code_map' is not one of ast-grep, map"}
    assert "context_pack_source='code_map'" in caplog.text
    assert not (tmp_path / context_pack_map_cache.MAP_DIR).exists()
