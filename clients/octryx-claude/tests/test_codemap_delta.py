"""The map delta names removed guards, dropped handler calls, moved routes, broken callers and untested changes."""

from __future__ import annotations

import json
from pathlib import Path

from octryx_claude.codemap import __main__ as codemap_cli
from octryx_claude.codemap import build_map
from octryx_claude.codemap.delta import base_test_id, delta, dump
from tests.codemap_support import fixture_copy

ITEMS = "app/routers/items.py"
READ_ITEM = "def read_item(item_id: int, "
ITEM_ROUTE = "GET /api/v1/items/{item_id}"


def _map(tmp_path: Path, name: str, edits: dict[str, list[tuple[str, str]]] | None = None) -> dict:
    root = fixture_copy(tmp_path / name)
    for relative, replacements in (edits or {}).items():
        path = root / relative
        text = path.read_text(encoding="utf-8")
        for old, new in replacements:
            assert old in text, (relative, old)
            text = text.replace(old, new)
        path.write_text(text, encoding="utf-8")
    return build_map(root)


def _facts(result: dict, kind: str) -> list[dict]:
    return [fact for fact in result["facts"] if fact["kind"] == kind]


def test_a_clean_pair_gives_no_facts(tmp_path):
    result = delta(_map(tmp_path, "base"), _map(tmp_path, "changed"))
    assert result == {"cut": [], "facts": [], "inputs_cut": False, "schema_version": 1}


def test_a_removed_depends_parameter_is_a_removed_guard(tmp_path):
    base = _map(tmp_path, "base", {ITEMS: [(READ_ITEM, READ_ITEM + "admin: str = Depends(require_admin), ")]})
    result = delta(base, _map(tmp_path, "changed"))
    assert _facts(result, "route_guard_removed") == [
        {"kind": "route_guard_removed", "route": ITEM_ROUTE, "handler": "app/routers/items.py#read_item",
         "guard": {"kind": "depends", "symbol": "app/security.py#require_admin", "via": "parameter"}}]
    assert not _facts(result, "route_guard_added")


def test_router_dependencies_removed_and_added_again(tmp_path):
    base = _map(tmp_path, "base")
    changed = _map(tmp_path, "changed", {ITEMS: [(', dependencies=[Depends(require_user)])', ")")]})
    removed = _facts(delta(base, changed), "route_guard_removed")
    assert sorted(fact["route"] for fact in removed) == ["GET /api/v1/items/{item_id}", "POST /api/v1/items/"]
    assert {fact["guard"]["via"] for fact in removed} == {"router"}
    added = _facts(delta(changed, base), "route_guard_added")
    assert sorted((fact["route"], fact["guard"]["symbol"]) for fact in added) == [
        ("GET /api/v1/items/{item_id}", "app/security.py#require_user"),
        ("POST /api/v1/items/", "app/security.py#require_user")]


def test_include_router_dependencies_removed(tmp_path):
    changed = _map(tmp_path, "changed", {"app/main.py": [(', dependencies=[Depends(require_user)])', ")")]})
    removed = _facts(delta(_map(tmp_path, "base"), changed), "route_guard_removed")
    assert {fact["guard"]["via"] for fact in removed} == {"include"}
    assert len(removed) == 4
    assert "GET /health" not in {fact["route"] for fact in removed}


def test_an_in_body_call_removed_from_a_handler_is_a_call_fact_not_a_guard(tmp_path):
    body = "    return create_item(name)"
    base = _map(tmp_path, "base", {ITEMS: [(body, '    require_admin("")\n' + body)]})
    changed = _map(tmp_path, "changed", {ITEMS: [(body, '    return {"name": name}')]})
    result = delta(base, changed)
    removed = _facts(result, "route_handler_call_removed")
    assert [(fact["route"], fact["callee"], fact["resolution"]) for fact in removed] == [
        ("POST /api/v1/items/", "app/security.py#require_admin", "resolved"),
        ("POST /api/v1/items/", "app/services/items.py#create_item", "resolved")]
    assert not _facts(result, "route_guard_removed")
    added = _facts(delta(changed, base), "route_handler_call_added")
    assert {fact["callee"] for fact in added} == {"app/security.py#require_admin", "app/services/items.py#create_item"}


def test_a_changed_prefix_moves_the_routes(tmp_path):
    changed = _map(tmp_path, "changed", {"app/routers/api.py": [('prefix="/ops"', 'prefix="/operations"')],
                                         "app/routers/orphan.py": [('prefix="/orphan"', 'prefix="/lonely"')]})
    result = delta(_map(tmp_path, "base"), changed)
    assert _facts(result, "route_changed") == [
        {"kind": "route_changed", "handler": "app/routers/admin.py#audit", "old": "GET /api/v1/ops/admin/audit",
         "new": "GET /api/v1/operations/admin/audit"},
        {"kind": "route_changed", "handler": "app/routers/admin.py#clear_cache",
         "old": "DELETE /api/v1/ops/admin/cache", "new": "DELETE /api/v1/operations/admin/cache"},
        {"kind": "route_changed", "handler": "app/routers/orphan.py#ping", "old": "GET /orphan/ping",
         "new": "GET /lonely/ping", "path_known": False}]
    assert not _facts(result, "route_removed") and not _facts(result, "route_added")


def test_a_removed_route(tmp_path):
    changed = _map(tmp_path, "changed", {"app/main.py": [('@app.get("/health")\n', "")]})
    assert _facts(delta(_map(tmp_path, "base"), changed), "route_removed") == [
        {"kind": "route_removed", "route": "GET /health", "handler": "app/main.py#health"}]


def test_a_signature_change_names_its_caller_outside_the_change(tmp_path):
    changed = _map(tmp_path, "changed", {"app/services/items.py": [
        ("def get_item(item_id: int)", "def get_item(item_id: int, strict: bool = False)")]})
    base = _map(tmp_path, "base")
    result = delta(base, changed, changed_files=["app/services/items.py"])
    [fact] = _facts(result, "caller_outside_change")
    assert fact["symbol"] == "app/services/items.py#get_item"
    assert (fact["caller"], fact["caller_file"], fact["resolution"]) == (
        "app/routers/items.py#read_item", ITEMS, "resolved")
    assert fact["old_signature_hash"] != fact["new_signature_hash"]
    assert delta(base, changed) == result
    assert not _facts(delta(base, changed, changed_files=["app/services/items.py", ITEMS]), "caller_outside_change")


def test_a_removed_symbol_names_its_remaining_callers(tmp_path):
    changed = _map(tmp_path, "changed", {"app/services/items.py": [("def reset() -> int:", "def wipe() -> int:")]})
    facts = _facts(delta(_map(tmp_path, "base"), changed), "caller_outside_change")
    assert [(fact["symbol"], fact["caller"], fact.get("removed")) for fact in facts] == [
        ("app/services/items.py#reset", "app/routers/admin.py#clear_cache", True)]


def test_a_file_that_no_longer_parses_is_named_and_its_symbols_are_not_called_removed(tmp_path):
    changed = _map(tmp_path, "changed", {"app/services/items.py": [("def reset() -> int:", "def reset( -> int:")]})
    result = delta(_map(tmp_path, "base"), changed)
    [fact] = _facts(result, "file_not_parsed")
    assert fact["path"] == "app/services/items.py" and fact["parse"] != "ok"
    assert not _facts(result, "caller_outside_change")


def test_untested_changes_reaching_tests_and_tests_not_run(tmp_path):
    changed = _map(tmp_path, "changed", {"app/services/items.py": [
        ("return ITEMS.get(item_id)", "return ITEMS.get(item_id) or None"),
        ("return requests.get(url).text", "return requests.get(url).text.strip()")]})
    ran = ["tests/test_items.py::test_create_and_read[1]"]
    base = _map(tmp_path, "base")
    result = delta(base, changed, ran_tests=ran)
    assert _facts(result, "untested_change") == [
        {"kind": "untested_change", "symbol": "app/services/items.py#remote_name"}]
    assert [(fact["symbol"], fact["test"], fact["sources"]) for fact in _facts(result, "reaching_test")] == [
        ("app/services/items.py#get_item", "tests/test_items.py::TestReset::test_reset", ["static"]),
        ("app/services/items.py#get_item", "tests/test_items.py::test_create_and_read", ["static"])]
    assert _facts(result, "reaching_test_not_run") == [
        {"kind": "reaching_test_not_run", "test": "tests/test_items.py::TestReset::test_reset",
         "symbols": ["app/services/items.py#get_item"]}]
    assert not _facts(delta(base, changed), "reaching_test_not_run")


def test_parametrized_ids_match_their_base_id():
    assert base_test_id("tests/t.py::C::test_x[a::b-1]") == "tests/t.py::C::test_x"
    assert base_test_id("tests/t.py::test_x") == "tests/t.py::test_x"


def test_the_same_maps_give_the_same_bytes_and_a_cut_is_named(tmp_path):
    base = _map(tmp_path, "base")
    changed = _map(tmp_path, "changed", {"app/main.py": [(', dependencies=[Depends(require_user)])', ")")]})
    assert dump(delta(base, changed)) == dump(delta(json.loads(dump(base)), json.loads(dump(changed))))
    capped = delta(base, changed, max_facts_per_kind=1)
    assert len(_facts(capped, "route_guard_removed")) == 1
    assert capped["cut"] == [{"kind": "route_guard_removed", "total": 4, "kept": 1,
                              "rule": "the first 1 route_guard_removed facts in canonical order"}]


def test_the_cli_writes_the_delta_and_exits_2_on_a_missing_map(tmp_path, capsys):
    base, changed = tmp_path / "base.json", tmp_path / "changed.json"
    base_map = _map(tmp_path, "b")
    changed_map = _map(tmp_path, "c", {"app/services/items.py": [
        ("return ITEMS.get(item_id)", "return ITEMS.get(item_id) or None")]})
    base.write_bytes(dump(base_map))
    changed.write_bytes(dump(changed_map))
    ran = tmp_path / "ran.txt"
    ran.write_text("tests/test_items.py::test_create_and_read\n\n", encoding="utf-8")
    out = tmp_path / "delta.json"
    assert codemap_cli.main(["delta", str(base), str(changed), "--ran", str(ran), "--out", str(out)]) == 0
    expected = dump(delta(base_map, changed_map, ran_tests=["tests/test_items.py::test_create_and_read"]))
    assert out.read_bytes() == expected
    assert codemap_cli.main(["delta", str(base), str(changed), "--ran", str(ran)]) == 0
    assert capsys.readouterr().out.encode("utf-8") == expected
    assert codemap_cli.main(["delta", str(base), str(tmp_path / "missing.json")]) == 2
    (tmp_path / "bad.json").write_text("[", encoding="utf-8")
    assert codemap_cli.main(["delta", str(tmp_path / "bad.json"), str(changed)]) == 2
    assert "cannot read the map" in capsys.readouterr().err
