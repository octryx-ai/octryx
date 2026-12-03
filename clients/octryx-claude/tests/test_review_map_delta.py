"""A Stop's change carries the code-map delta unless `review_map_facts` is off (off builds and sends nothing): the facts
between the base commit and the working tree, over the budget or the size a skipped state."""

from __future__ import annotations

import io
import json
import logging
import subprocess
from pathlib import Path

import httpx
import pytest

from octryx_claude import context_pack_map_cache, hooks, review_map_delta, run_contract
from octryx_claude.codemap import delta as delta_module
from tests.codemap_support import fixture_copy
from tests.run_contract_support import _contract

from .conftest import BASE_URL

KEY = "5d1e0c4a-3b1e-4c1b-9f55-1d1c1b1a1f10"
ITEMS = "fastapi_app/app/routers/items.py"
READ_ITEM = "def read_item(item_id: int, "
GUARD = "admin: str = Depends(require_admin), "


def _git(root: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(root), "-c", "user.email=t@t", "-c", "user.name=t", *args],
                          capture_output=True, text=True, check=True).stdout.strip()


@pytest.fixture
def repo(tmp_path) -> tuple[Path, str]:
    root = tmp_path / "repo"
    fixture_copy(root)
    items = root / ITEMS
    items.write_text(items.read_text(encoding="utf-8").replace(READ_ITEM, READ_ITEM + GUARD), encoding="utf-8")
    _git(root, "init", "-q")
    _git(root, "add", "-A")
    _git(root, "commit", "-qm", "base")
    base = _git(root, "rev-parse", "HEAD")
    items.write_text(items.read_text(encoding="utf-8").replace(GUARD, ""), encoding="utf-8")
    return root, base


@pytest.fixture(autouse=True)
def no_override(monkeypatch):
    monkeypatch.delenv(review_map_delta.SETTING_ENV, raising=False)


def _contract_for(base: str) -> dict:
    return _contract(facts={"base_sha": base},
                     preparation={"environment": {"app_folder": "fastapi_app"}})


def _stop(state, monkeypatch, root: Path, base: str) -> dict:
    run_contract.remember(state, KEY, {"workflow_run": _contract_for(base)})
    hook_input = {"hook_event_name": "Stop", "stop_hook_active": False, "cwd": str(root)}
    monkeypatch.setattr("sys.stdin", io.TextIOWrapper(io.BytesIO(json.dumps(hook_input).encode())))
    for name, value in (("OCTRYX_BASE_URL", BASE_URL), ("OCTRYX_SESSION_KEY", KEY), ("OCTRYX_WORKSPACE_ID", "ws-1"),
                        ("CLAUDE_PROJECT_DIR", str(root))):
        monkeypatch.setenv(name, value)
    sent: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/sessions/verification"):
            sent.append(json.loads(request.content))
        return httpx.Response(200, json={"state": "ok"})

    hooks.run_stop(state, httpx.Client(transport=httpx.MockTransport(handler)))
    return sent[0][run_contract.FACTS_KEY]


def _no_map(monkeypatch) -> None:
    def fail(*_args, **_kwargs):
        raise AssertionError("no map is built with review_map_facts off")

    monkeypatch.setattr(context_pack_map_cache, "build_map", fail)
    monkeypatch.setattr(review_map_delta, "build_map", fail)


def test_off_the_stop_sends_its_change_and_no_delta(state, repo, monkeypatch):
    root, base = repo
    (state.root / "config.json").write_text(json.dumps({review_map_delta.SETTING: "off"}))
    _no_map(monkeypatch)
    facts = _stop(state, monkeypatch, root, base)
    assert GUARD.strip(", ") in facts["change"]["patch"]
    assert "code_map_delta" not in facts
    assert not (state.root / context_pack_map_cache.MAP_DIR).exists()


def test_on_by_default_the_stop_sends_the_removed_guard_with_its_change(state, repo, monkeypatch):
    root, base = repo
    (state.root / "config.json").unlink(missing_ok=True)
    facts = _stop(state, monkeypatch, root, base)
    removed = [fact for fact in facts["code_map_delta"]["facts"] if fact["kind"] == "route_guard_removed"]
    assert removed == [{"kind": "route_guard_removed", "route": "GET /api/v1/items/{item_id}",
                        "handler": "app/routers/items.py#read_item",
                        "guard": {"kind": "depends", "symbol": "app/security.py#require_admin", "via": "parameter"}}]
    assert facts["code_map_delta"]["schema_version"] == 1
    assert _git(root, "worktree", "list").count("\n") == 0 and _git(root, "status", "--porcelain") == f"M {ITEMS}"
    assert not list((state.root / review_map_delta.SCRATCH_DIR).iterdir())


def test_the_environment_overrides_the_setting(state, repo, monkeypatch):
    root, base = repo
    monkeypatch.setenv(review_map_delta.SETTING_ENV, "off")
    (state.root / "config.json").write_text(json.dumps({review_map_delta.SETTING: "on"}))
    _no_map(monkeypatch)
    reported = {"change": run_contract.change(root, base)}
    assert review_map_delta.attach(state.root, _contract_for(base), root, reported) == reported


def test_an_unknown_value_is_refused_and_reported(state, repo, monkeypatch, caplog):
    root, base = repo
    monkeypatch.setenv(review_map_delta.SETTING_ENV, "yes")
    _no_map(monkeypatch)
    with caplog.at_level(logging.WARNING):
        found = review_map_delta.attach(state.root, _contract_for(base), root,
                                        {"change": run_contract.change(root, base)})
    assert found["code_map_delta"] == {"state": "skipped", "reason": "setting",
                                       "detail": "OCTRYX_REVIEW_MAP_FACTS='yes' is not one of off, on"}
    assert "OCTRYX_REVIEW_MAP_FACTS='yes'" in caplog.text


def test_over_the_budget_the_delta_is_a_skipped_state(state, repo, monkeypatch):
    root, base = repo
    monkeypatch.setenv(review_map_delta.SETTING_ENV, "on")
    found = review_map_delta.attach(state.root, _contract_for(base), root,
                                    {"change": run_contract.change(root, base)}, budget=0.0)
    assert found["code_map_delta"] == {"state": "skipped", "reason": "budget"}


def test_a_delta_over_the_size_is_cut_per_kind_and_says_so(state, repo, monkeypatch):
    root, base = repo
    monkeypatch.setattr(review_map_delta, "MAX_DELTA_BYTES", 600)
    real = delta_module.delta

    def many(base_map, changed_map, **kwargs):
        found = real(base_map, changed_map, **kwargs)
        limit = kwargs["max_facts_per_kind"]
        extra = [{"kind": "untested_change", "symbol": f"app/x.py#f{index:03}"} for index in range(40)]
        cut = [{"kind": "untested_change", "total": 40, "kept": limit}] if limit < 40 else []
        return {**found, "facts": extra[:limit], "cut": cut}

    monkeypatch.setattr(review_map_delta, "delta", many)
    found = review_map_delta.compute(state.root, root / "fastapi_app", base)
    assert len(review_map_delta.dump(found)) <= 600
    assert found["cut"] == [{"kind": "untested_change", "total": 40, "kept": len(found["facts"])}]
    monkeypatch.setattr(review_map_delta, "MAX_DELTA_BYTES", 10)
    assert review_map_delta.compute(state.root, root / "fastapi_app", base)["reason"] == "size"


def test_a_change_without_a_patch_gets_no_delta(state, tmp_path, monkeypatch):
    monkeypatch.setenv(review_map_delta.SETTING_ENV, "on")
    _no_map(monkeypatch)
    for change in ({"base": "abc", "base_unavailable": True}, {"base": "abc", "patch": ""}):
        assert review_map_delta.attach(state.root, {}, tmp_path, {"change": change}) == {"change": change}
