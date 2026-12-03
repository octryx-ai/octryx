"""The launcher's code-map delta rendered as one fenced facts section of the review input."""

from __future__ import annotations

from app.services.workflow_runs.review.map_facts import (
    MAP_FACTS_TITLE,
    MAX_MAP_FACTS_CHARS,
    MAX_NAME_CHARS,
    render_map_facts,
)

FENCE = "0011223344556677"
ROUTE = {"route": "GET /admin/users", "handler": "app/admin.py#list_users"}


def _body(delta: dict) -> str:
    text = render_map_facts(delta, FENCE)
    assert text.startswith(f"<<<code map facts {FENCE}>>>\n{MAP_FACTS_TITLE}\n")
    assert text.endswith(f"\n<<<end code map facts {FENCE}>>>")
    return text


def test_every_kind_reads_as_a_plain_sentence_grouped_by_kind():
    text = _body({"schema_version": 1, "facts": [
        {"kind": "route_guard_removed", **ROUTE, "guard": {"via": "router", "kind": "depends",
                                                           "symbol": "app/auth.py#require_admin"}},
        {"kind": "route_guard_added", **ROUTE, "entry": {"via": "parameter", "kind": "security",
                                                         "unknown": "Security(scheme)"}},
        {"kind": "route_handler_call_removed", **ROUTE, "callee": "app/audit.py#log", "resolution": "resolved"},
        {"kind": "route_handler_call_added", **ROUTE, "text": "helper()", "candidates": ["a#helper", "b#helper"],
         "resolution": "ambiguous"},
        {"kind": "route_changed", "handler": "app/admin.py#list_users", "old": "GET /admin/users",
         "new": "GET /users"},
        {"kind": "route_removed", **ROUTE}, {"kind": "route_added", **ROUTE, "path_known": False},
        {"kind": "caller_outside_change", "symbol": "app/pay.py#total", "caller": "app/cart.py#checkout",
         "caller_file": "app/cart.py", "line": 12, "resolution": "resolved"},
        {"kind": "caller_outside_change", "symbol": "app/pay.py#old", "caller": "app/cart.py#sum",
         "caller_file": "app/cart.py", "resolution": "name_only", "removed": True},
        {"kind": "untested_change", "symbol": "app/pay.py#total"},
        {"kind": "reaching_test", "symbol": "app/pay.py#total", "test": "tests/test_pay.py::test_total",
         "sources": ["static"]},
        {"kind": "reaching_test_not_run", "symbol": "app/pay.py#total", "test": "tests/test_pay.py::test_total"}]})
    for expected in (
            "Route guards removed:\n- Route GET /admin/users, handler app/admin.py#list_users: guard depends "
            "app/auth.py#require_admin (router level) removed.",
            "guard security unresolved (Security(scheme)) (parameter level) added.",
            "call to app/audit.py#log removed (resolved).",
            "call to helper() (candidates: a#helper, b#helper) added (ambiguous).",
            "Handler app/admin.py#list_users: route GET /admin/users -> GET /users.",
            "Routes removed:\n- Route GET /admin/users, handler app/admin.py#list_users: removed.",
            "Route GET /admin/users (path not fully known), handler app/admin.py#list_users: added.",
            "app/pay.py#total changed its signature; caller app/cart.py#checkout in app/cart.py:12 is outside the "
            "change (resolved).",
            "app/pay.py#old was removed; caller app/cart.py#sum in app/cart.py is outside",
            "app/pay.py#total: reached by tests/test_pay.py::test_total (static).",
            "tests/test_pay.py::test_total reaches app/pay.py#total but did not run in the pipeline."):
        assert expected in text
    assert "untested" not in text and "no test reaches" not in text


def test_an_empty_or_malformed_delta_adds_no_section_and_unknown_kinds_render_generically():
    assert render_map_facts({}, FENCE) == render_map_facts({"facts": []}, FENCE) == ""
    assert render_map_facts([], FENCE) == ""  # type: ignore[arg-type]
    text = _body({"facts": [{"kind": "future_kind", "b": 2, "a": "x"}, "not a fact", {"no_kind": 1}]})
    assert "Other facts (future_kind):\n- a=x, b=2" in text and "Other facts (unknown):\n- no_kind=1" in text


def test_the_section_is_capped_and_says_what_it_leaves_out_and_what_the_launcher_cut():
    facts = [{"kind": "reaching_test", "symbol": f"app/mod.py#function_{index:04d}", "test": "tests/t.py::t",
              "sources": ["static"]} for index in range(500)]
    text = _body({"facts": [*facts, {"kind": "reaching_test", "cut": 7}],
                  "cut": [{"kind": "reaching_test", "total": 700, "kept": 500}]})
    assert len(text) < MAX_MAP_FACTS_CHARS + 200
    shown = text.count("reached by tests/t.py::t")
    assert 0 < shown < 500 and f"... {500 - shown} more facts not shown" in text
    capped = _body({"facts": facts[:2], "inputs_cut": True,
                    "cut": [{"kind": "reaching_test", "total": 700, "kept": 500}]})
    assert "The launcher left out 200 reaching_test facts." in capped
    assert "The code maps behind these facts were cut" in capped
    assert "The launcher left out 7 reaching_test facts." in _body({"facts": [{"kind": "reaching_test", "cut": 7}]})


def test_one_long_name_is_cut_so_it_cannot_crowd_out_the_other_facts():
    long_name = "app/x.py#" + "a" * 5000
    text = _body({"facts": [{"kind": "route_removed", "route": "GET /x", "handler": long_name},
                            {"kind": "route_removed", "route": "GET /y", "handler": "app/y.py#kept"}]})
    assert long_name not in text and f"{long_name[:MAX_NAME_CHARS]}[... " in text
    assert "app/y.py#kept" in text and len(text) < MAX_MAP_FACTS_CHARS



def test_untested_change_facts_and_their_cuts_are_not_shown_to_the_reviewer():
    only = {"facts": [{"kind": "untested_change", "symbol": "app/pay.py#total"}],
            "cut": [{"kind": "untested_change", "total": 9, "kept": 1, "rule": "per_kind"}]}
    assert render_map_facts(only, FENCE) == ""
    text = _body({**only, "facts": [*only["facts"], {"kind": "route_removed", "route": "GET /x", "handler": "a#b"}]})
    assert "untested" not in text and "app/pay.py#total" not in text and "Routes removed:" in text
