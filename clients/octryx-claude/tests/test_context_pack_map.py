"""The context pack from the code map: resolved callers, the tests that reach a symbol, routes with their auth, the
resolution gate, the paths it names, the map cache and the ast-grep path for apps without Python."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import threading
from pathlib import Path

import pytest

from octryx_claude import context_pack, context_pack_map, context_pack_map_cache, context_pack_structure
from octryx_claude.codemap import dump
from octryx_claude.context_pack_facts import SOURCE_ENV, read_facts
from octryx_claude.context_pack_rank import rank
from tests.codemap_support import fixture_copy, write

AST_GREP = Path(sys.executable).parent / "ast-grep"
WORDS = ["alpha", "bravo", "charlie", "delta", "echo", "foxtrot", "golf", "hotel", "india", "juliet", "kilo", "lima",
         "mike", "november", "oscar", "papa", "quebec", "romeo", "sierra", "tango", "uniform", "victor", "whiskey",
         "xray", "yankee", "zulu", "amber", "basil", "cedar", "daisy", "ember", "fable", "garnet", "hazel", "iris",
         "jasper", "koala", "lotus", "maple", "nectar"]
LEDGER = WORDS[:12]


def _commit(root: Path) -> Path:
    for args in (["init", "-q"], ["add", "-A"], ["-c", "user.name=t", "-c", "user.email=t@t.invalid", "commit", "-qm",
                                                "base"]):
        subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True)
    return root


@pytest.fixture
def app(tmp_path) -> Path:
    return _commit(fixture_copy(tmp_path))


@pytest.fixture(autouse=True)
def map_source(monkeypatch):
    monkeypatch.setenv(SOURCE_ENV, "map")


def _maps(state: Path) -> list[Path]:
    return [path for path in (state / "code-map").glob("*.json") if path.name != context_pack_map_cache.INDEX_FILE]


def _build(state: Path, root: Path, description: str, title: str = "Items") -> tuple[str, dict]:
    return context_pack.build(state, str(root), {"phase": "implement", "app_folder": ".",
                                                 "item": {"title": title, "description": description}})


def _line(text: str, start: str) -> str:
    return next(line for line in text.splitlines() if line.startswith(start))


def test_callers_come_resolved_first_then_by_name_and_never_ambiguous(tmp_path, app):
    text, event = _build(tmp_path / "state", app, "`normalize_name` and `slugify` drop accents.")
    assert event["source"] == "code_map"
    assert _line(text, "- `normalize_name`") == ("- `normalize_name` app/text.py:1; called from app/text.py:6 "
                                                 "`slugify`, app/services/items.py:11 `create_item` (by name only)")
    assert "called from app/services/items.py" not in _line(text, "- `slugify` app/text.py")
    assert "called from" not in _line(text, "- `slugify` app/legacy_text.py"), "an ambiguous call names no caller"


def test_tests_are_the_ones_that_reach_the_ranked_symbols(tmp_path, app):
    text, event = _build(tmp_path / "state", app, "`get_item` returns a copy.")
    assert "- tests/test_items.py::TestReset::test_reset" in text
    assert "- tests/test_items.py::test_create_and_read" in text
    assert "test_store_saves" not in text and event["tests"] == 2


def test_routes_show_the_full_path_their_guards_and_unknown_guards(tmp_path, app):
    text, _event = _build(tmp_path / "state", app, "`clear_cache` and `ping` log their caller.")
    assert ("- DELETE /api/v1/ops/admin/cache -> `clear_cache` app/routers/admin.py:12 [dependencies: audit_request, "
            "require_user, Depends(make_guard('ops')) (unknown)]") in text
    assert ("- GET /orphan/ping (full path unknown) -> `ping` app/routers/orphan.py:7 [dependencies: unknown: not "
            "reached from an app in the map]") in text, "an unmounted route is never shown as unguarded"


def test_a_route_named_by_the_item_leads_to_its_handler_by_the_full_path(tmp_path, app):
    text, _event = _build(tmp_path / "state", app, "POST /api/v1/items/ rejects an empty name.")
    assert "- POST /api/v1/items/ -> `add_item` app/routers/items.py:16" in text
    text, _event = _build(tmp_path / "state", app, "GET /items/{item_id} returns a copy.")
    assert "- GET /api/v1/items/{item_id} -> `read_item` app/routers/items.py:11" in text, "the path in its router"
    text, _event = _build(tmp_path / "state", app, "GET /audit is slow.")
    assert text == "", "one segment names no route"


def test_the_event_lists_every_path_the_pack_names(tmp_path, app):
    _text, event = _build(tmp_path / "state", app, "`clear_cache` and `create_item` log their caller.")
    assert event["paths"] == sorted(set(event["paths"]))
    assert {"app/routers/admin.py", "app/services/items.py", "tests/test_admin.py",
            "tests/test_items.py"} <= set(event["paths"])
    assert all(not path.startswith("/") and (app / path).is_file() for path in event["paths"])


def test_coverage_edges_are_preferred_to_static_ones():
    facts = context_pack_map.facts({"symbols": [], "calls": [], "test_edges": [
        {"test": "t/test_a.py::test_static", "symbol": "a.py#f", "source": "static"},
        {"test": "t/test_a.py::test_run", "symbol": "a.py#f", "source": "coverage"},
        {"test": "t/test_a.py::test_other", "symbol": "a.py#g", "source": "static"}]}, "app/")
    assert context_pack_map.tests(facts, ["a.py#f", "a.py#g"]) == ["app/t/test_a.py::test_run",
                                                                   "app/t/test_a.py::test_other"]


def _ledger(root: Path, imported: bool) -> Path:
    write(root, "billing/__init__.py", "")
    write(root, "billing/ledger.py", "".join(f"def refund_ledger_{word}():\n    return 1\n\n\n" for word in LEDGER))
    write(root, "billing/other.py", "".join(f"def {word}_{other}_value():\n    return 2\n\n\n"
                                            for word in WORDS for other in WORDS[:2]))
    head = f"from billing.ledger import {', '.join(f'refund_ledger_{word}' for word in LEDGER)}\n\n\n"
    write(root, "billing/jobs.py", (head if imported else "") + "def run_all():\n"
          + "".join(f"    refund_ledger_{word}()\n" for word in LEDGER))
    return _commit(root)


LEDGER_ITEM = {"title": "Refund ledger entries twice", "description": "The refund ledger books each entry twice."}


def test_a_words_only_pack_linked_only_by_name_is_not_sent(tmp_path):
    root = _ledger(tmp_path / "repo", imported=False)
    text, event = _build(tmp_path / "state", root, **LEDGER_ITEM)
    assert (text, event["confident"], event["paths"]) == ("", 0, [])
    facts = read_facts(tmp_path / "state", str(root), ".")
    words_only, _stats = context_pack.render(LEDGER_ITEM, facts.structure, facts.routes)
    assert words_only, "without the resolution rule the same words would have sent it"


def test_a_words_only_pack_with_resolved_callers_is_sent(tmp_path):
    root = _ledger(tmp_path / "repo", imported=True)
    text, event = _build(tmp_path / "state", root, **LEDGER_ITEM)
    assert event["confident"] == 1 and "called from billing/jobs.py:5 `run_all`" in text


def test_the_map_is_cached_and_the_newest_one_feeds_the_next_build(tmp_path, app, monkeypatch):
    previous = []
    real = context_pack_map_cache.build_map

    def counted(root, **kwargs):
        previous.append(kwargs.get("previous"))
        return real(root, **kwargs)

    monkeypatch.setattr(context_pack_map_cache, "build_map", counted)
    state = tmp_path / "state"
    _build(state, app, "`get_item` returns a copy.")
    [first] = _maps(state)
    built = context_pack_map_cache.load(state, first.stem)
    assert previous == [None] and first.read_bytes() == dump(built)
    for path in (state / "context-pack").glob("*.json"):
        path.unlink()
    _build(state, app, "`get_item` returns a copy.")
    assert previous == [None], "an unchanged folder reuses its map without a build"
    for number in range(context_pack_map_cache.KEEP_MAPS + 2):
        write(app, "app/text.py", (app / "app" / "text.py").read_text() + f"\n\ndef extra_{number}():\n    return 1\n")
        _text, event = _build(state, app, "`get_item` returns a copy.")
        assert previous[-1]["fingerprint"] != event["fingerprint"]
    assert previous[1]["fingerprint"] == built["fingerprint"], "the newest cached map is the incremental base"
    assert len(_maps(state)) == context_pack_map_cache.KEEP_MAPS


def test_an_app_without_python_keeps_the_ast_grep_structure(tmp_path, monkeypatch):
    monkeypatch.setattr(context_pack_structure, "ast_grep", lambda: str(AST_GREP))
    root = tmp_path / "repo"
    write(root, "web/orders.ts", "export function cancelOrder(id: string) { return refundPayment(id); }\n"
                                 "export function refundPayment(id: string) { return id; }\n")
    _commit(root)
    text, event = _build(tmp_path / "state", root, "`cancelOrder` must refund.")
    assert (event["source"], event["definitions"]) == ("ast_grep", 2)
    assert "`cancelOrder` web/orders.ts:1" in text and event["paths"] == ["web/orders.ts"]
    assert not (tmp_path / "state" / "code-map").exists()


def test_files_no_map_adapter_claims_keep_their_ast_grep_structure_beside_the_map(tmp_path, monkeypatch):
    monkeypatch.setattr(context_pack_structure, "ast_grep", lambda: str(AST_GREP))
    root = tmp_path / "repo"
    write(root, "api/orders.py", "def cancel_order(order_id):\n    return order_id\n")
    write(root, "web/orders.ts", "export function cancelOrderButton(id: string) { return id; }\n")
    _commit(root)
    text, event = _build(tmp_path / "state", root, "`cancel_order` and `cancelOrderButton` disagree.")
    assert (event["source"], event["definitions"]) == ("code_map", 2)
    assert "`cancel_order` api/orders.py:1" in text and "`cancelOrderButton` web/orders.ts:1" in text
    again, cached = _build(tmp_path / "state", root, "`cancel_order` and `cancelOrderButton` disagree.")
    assert (again, cached["cached"]) == (text, True)


def test_a_map_past_the_budget_gives_the_ast_grep_pack_now_and_the_map_pack_next_turn(tmp_path, app, monkeypatch):
    monkeypatch.setattr(context_pack_structure, "ast_grep", lambda: str(AST_GREP))
    release = threading.Event()
    real = context_pack_map_cache.build_map

    def slow(root, **kwargs):
        release.wait(5)
        return real(root, **kwargs)

    monkeypatch.setattr(context_pack_map_cache, "build_map", slow)
    monkeypatch.setattr(context_pack_structure, "SCAN_TIMEOUT", 0.05)
    state = tmp_path / "state"
    text, event = _build(state, app, "`get_item` returns a copy.")
    assert (event["source"], event["cut"]) == ("ast_grep", 1) and "`get_item` app/services/items.py" in text
    assert not list((state / "context-pack").glob("*.json")), "an over-budget turn is not cached"
    [(worker, _box)] = context_pack_map_cache._RUNNING.values()
    release.set()
    worker.join(10)
    text, event = _build(state, app, "`get_item` returns a copy.")
    assert (event["source"], event["cut"]) == ("code_map", 0) and "tests/test_items.py::TestReset::test_reset" in text


def test_a_build_in_flight_is_waited_for_and_never_started_twice(tmp_path, app, monkeypatch):
    release, builds = threading.Event(), []
    real = context_pack_map_cache.build_map

    def slow(root, **kwargs):
        builds.append(root)
        release.wait(5)
        return real(root, **kwargs)

    monkeypatch.setattr(context_pack_map_cache, "build_map", slow)
    state = tmp_path / "state"
    assert context_pack_map_cache.obtain(state, app, 0.05) == (None, "timeout")
    assert context_pack_map_cache.obtain(state, app, 0.05) == (None, "timeout")
    threading.Timer(0.1, release.set).start()
    code_map, status = context_pack_map_cache.obtain(state, app, 5)
    assert (len(builds), status) == (1, "cached") and code_map["symbols"]


def test_the_map_cache_keeps_only_existing_recently_used_folders(tmp_path, monkeypatch):
    monkeypatch.setattr(context_pack_map_cache, "KEEP_FOLDERS", 3)
    state, folders = tmp_path / "state", [tmp_path / f"item-{number}" for number in range(5)]
    for number, folder in enumerate(folders):
        folder.mkdir()
        context_pack_map_cache.store(state, folder, {"fingerprint": f"map{number}", "symbols": []})
    assert sorted(path.stem for path in _maps(state)) == ["map2", "map3", "map4"]
    shutil.rmtree(folders[3])
    context_pack_map_cache.store(state, folders[4], {"fingerprint": "map5", "symbols": []})
    assert sorted(path.stem for path in _maps(state)) == ["map2", "map4", "map5"], "a removed worktree's map goes"
    assert context_pack_map_cache.newest(state, folders[4])["fingerprint"] == "map5"


def _break(path: Path) -> None:
    data = json.loads(path.read_text())
    data["symbols"][0].pop("path")
    path.write_text(json.dumps(data))


def test_a_map_with_broken_records_is_deleted_and_built_again(tmp_path, app, monkeypatch):
    state = tmp_path / "state"
    _build(state, app, "`get_item` returns a copy.")
    [cached] = _maps(state)
    _break(cached)
    for path in (state / "context-pack").glob("*.json"):
        path.unlink()
    builds = []
    real = context_pack_map_cache.build_map
    monkeypatch.setattr(context_pack_map_cache, "build_map", lambda root, **kwargs: builds.append(1) or real(root,
                                                                                                          **kwargs))
    text, event = _build(state, app, "`get_item` returns a copy.")
    assert (event["source"], len(builds)) == ("code_map", 1) and "`get_item`" in text
    assert context_pack_map_cache.load(state, cached.stem)["symbols"][0]["path"]


def test_a_map_broken_again_leaves_the_app_to_ast_grep(tmp_path, app, monkeypatch):
    monkeypatch.setattr(context_pack_structure, "ast_grep", lambda: str(AST_GREP))
    real = context_pack_map_cache.build_map

    def broken(root, **kwargs):
        code_map = real(root, **kwargs)
        code_map["symbols"][0].pop("path")
        return code_map

    monkeypatch.setattr(context_pack_map_cache, "build_map", broken)
    text, event = _build(tmp_path / "state", app, "`get_item` returns a copy.")
    assert event["source"] == "ast_grep" and "`get_item` app/services/items.py" in text


def test_a_map_symbol_linked_only_by_name_is_not_excused_by_another_language(tmp_path, monkeypatch):
    monkeypatch.setattr(context_pack_structure, "ast_grep", lambda: str(AST_GREP))
    root = tmp_path / "repo"
    write(root, "web/ledger.ts", "export function refundLedgerEntries() { return 1; }\n")
    _ledger(root, imported=False)
    text, event = _build(tmp_path / "state", root, **LEDGER_ITEM)
    facts = read_facts(tmp_path / "state", str(root), ".")
    ranked = rank(facts.structure, facts.routes, LEDGER_ITEM, {"symbols": context_pack.MAX_SYMBOLS, "files": 10})
    assert {"web/ledger.ts", "billing/ledger.py"} <= {file for _score, file, _name, _line in ranked.symbols}
    assert (text, event["confident"]) == ("", 0)
    assert context_pack_map.supported(facts.code_map, [None], named=False), "no map symbol: the ast-grep rule alone"
