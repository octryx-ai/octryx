"""Route facts of a map delta: routes paired by handler (then by method and path), their auth and in-body calls."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

Route = dict[str, Any]


def route_id(route: Route) -> str:
    return f"{route['method']} {route['path']}"


def _named(route: Route, key: str = "route") -> dict[str, Any]:
    named: dict[str, Any] = {key: route_id(route)}
    if not route.get("path_known", True):
        named["path_known"] = False
    return named


def _place(route: Route) -> tuple[str, str]:
    return route["method"], route["path"]


def _auth_key(entry: dict[str, Any]) -> tuple[str, str, str]:
    target = entry.get("symbol") or f"unknown:{entry.get('unknown')}"
    return str(entry.get("via")), str(entry.get("kind")), target


def _exact(base: list[Route], changed: list[Route]) -> tuple[list[tuple[Route, Route]], list[Route], list[Route]]:
    pairs, rest_base, rest_changed = [], [], sorted(changed, key=_place)
    for route in sorted(base, key=_place):
        match = next((item for item in rest_changed if _place(item) == _place(route)), None)
        if match is None:
            rest_base.append(route)
        else:
            rest_changed.remove(match)
            pairs.append((route, match))
    return pairs, rest_base, rest_changed


# Exact method and path first, then the rest in sorted order: a handler mounted twice keeps both identities apart.
def _pair_within(base: list[Route], changed: list[Route]) -> tuple[list[tuple[Route, Route]], list[Route], list[Route]]:
    pairs, rest_base, rest_changed = _exact(base, changed)
    count = min(len(rest_base), len(rest_changed))
    pairs += list(zip(rest_base[:count], rest_changed[:count], strict=True))
    return pairs, rest_base[count:], rest_changed[count:]


# Identity is the handler; a handler that moved keeps its route identity when method and path are unchanged.
def pair_routes(base: list[Route], changed: list[Route]) -> tuple[list[tuple[Route, Route]], list[Route], list[Route]]:
    by_handler: dict[str, tuple[list[Route], list[Route]]] = defaultdict(lambda: ([], []))
    for route in base:
        by_handler[route["handler"]][0].append(route)
    for route in changed:
        by_handler[route["handler"]][1].append(route)
    pairs, removed, added = [], [], []
    for handler in sorted(by_handler):
        found, gone, new = _pair_within(*by_handler[handler])
        pairs.extend(found)
        removed.extend(gone)
        added.extend(new)
    moved, removed, added = _exact(removed, added)
    return pairs + moved, removed, added


def _guard_facts(old: Route, new: Route) -> list[dict[str, Any]]:
    before = {_auth_key(entry): entry for entry in old.get("auth", [])}
    after = {_auth_key(entry): entry for entry in new.get("auth", [])}
    named = {**_named(new), "handler": new["handler"]}
    if old["handler"] != new["handler"]:
        named["base_handler"] = old["handler"]
    gone, new = sorted(set(before) - set(after)), sorted(set(after) - set(before))
    return [{"kind": "route_guard_removed", **named, "guard": before[key]} for key in gone] + \
        [{"kind": "route_guard_added", **named, "guard": after[key]} for key in new]


def _call_key(call: dict[str, Any]) -> tuple:
    if call.get("callee"):
        return call["resolution"], call["callee"]
    return call["resolution"], tuple(call.get("candidates") or ()), call.get("text")


def _calls_by_caller(calls: list[dict[str, Any]]) -> dict[str, dict[tuple, dict[str, Any]]]:
    found: dict[str, dict[tuple, dict[str, Any]]] = defaultdict(dict)
    for call in sorted(calls, key=lambda item: (item.get("line") or 0, str(item.get("text")))):
        found[call["caller"]].setdefault(_call_key(call), call)
    return found


def _callee(call: dict[str, Any]) -> dict[str, Any]:
    shown = {"resolution": call["resolution"], "text": call.get("text"), "line": call.get("line")}
    if call.get("callee"):
        return {**shown, "callee": call["callee"]}
    return {**shown, "candidates": list(call.get("candidates") or [])}


def _call_facts(old: Route, new: Route, base_calls: dict, changed_calls: dict) -> list[dict[str, Any]]:
    before, after = base_calls.get(old["handler"], {}), changed_calls.get(new["handler"], {})
    named = {**_named(new), "handler": new["handler"]}
    return [{"kind": "route_handler_call_removed", **named, **_callee(before[key])}
            for key in sorted(set(before) - set(after), key=repr)] + \
        [{"kind": "route_handler_call_added", **named, **_callee(after[key])}
         for key in sorted(set(after) - set(before), key=repr)]


def _moved(old: Route, new: Route) -> list[dict[str, Any]]:
    if _place(old) == _place(new):
        return []
    fact = {"kind": "route_changed", "handler": new["handler"], "old": route_id(old), "new": route_id(new)}
    if not (old.get("path_known", True) and new.get("path_known", True)):
        fact["path_known"] = False
    return [fact]


def route_facts(base_map: dict[str, Any], changed_map: dict[str, Any]) -> list[dict[str, Any]]:
    pairs, removed, added = pair_routes(base_map.get("routes", []), changed_map.get("routes", []))
    base_calls = _calls_by_caller(base_map.get("calls", []))
    changed_calls = _calls_by_caller(changed_map.get("calls", []))
    facts: list[dict[str, Any]] = []
    for old, new in pairs:
        facts += _moved(old, new) + _guard_facts(old, new) + _call_facts(old, new, base_calls, changed_calls)
    facts += [{"kind": "route_removed", **_named(route), "handler": route["handler"]} for route in removed]
    facts += [{"kind": "route_added", **_named(route), "handler": route["handler"]} for route in added]
    return facts


__all__ = ["pair_routes", "route_facts", "route_id"]
