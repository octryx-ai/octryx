"""Symbol facts of a map delta: callers outside the change, changed symbols no test reaches, and the tests that do."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

CALLER_RESOLUTIONS = ("resolved", "name_only")  # ambiguous calls never name a caller


def files_changed(base_map: dict[str, Any], changed_map: dict[str, Any]) -> set[str]:
    before = {record["path"]: record.get("sha256") for record in base_map.get("files", [])}
    after = {record["path"]: record.get("sha256") for record in changed_map.get("files", [])}
    return {path for path in set(before) | set(after) if before.get(path) != after.get(path)}


# A changed file the changed map could not parse has unknown symbols, not removed ones; the delta says so instead.
def unparsed_files(base_map: dict[str, Any], changed_map: dict[str, Any]) -> dict[str, str]:
    before = {record["path"]: record.get("sha256") for record in base_map.get("files", [])}
    return {record["path"]: record["parse"] for record in changed_map.get("files", [])
            if record.get("parse") not in (None, "ok") and before.get(record["path"]) != record.get("sha256")}


def _test_files(*maps: dict[str, Any]) -> set[str]:
    return {record["path"] for code_map in maps for record in code_map.get("files", []) if record.get("role") == "test"}


def _symbols(code_map: dict[str, Any], skip: set[str]) -> dict[str, dict[str, Any]]:
    return {record["id"]: record for record in code_map.get("symbols", []) if record["path"] not in skip}


def _callers(calls: list[dict[str, Any]], subjects: set[str]) -> dict[str, dict[str, dict[str, Any]]]:
    found: dict[str, dict[str, dict[str, Any]]] = defaultdict(dict)
    for call in calls:
        callee = call.get("callee")
        if callee not in subjects or call.get("resolution") not in CALLER_RESOLUTIONS:
            continue
        known = found[callee].get(call["caller"])
        rank = (CALLER_RESOLUTIONS.index(call["resolution"]), call.get("line") or 0)
        if known is None or rank < (CALLER_RESOLUTIONS.index(known["resolution"]), known.get("line") or 0):
            found[callee][call["caller"]] = call
    return found


def _caller_facts(subjects: dict[str, tuple[dict[str, Any], dict[str, Any] | None]],
                  callers: dict[str, dict[str, dict[str, Any]]], symbols: dict[str, dict[str, Any]],
                  outside: set[str], skip: set[str]) -> list[dict[str, Any]]:
    facts = []
    for subject, (old, new) in sorted(subjects.items()):
        for caller, call in sorted(callers.get(subject, {}).items()):
            record = symbols.get(caller)
            if record is None or record["path"] in outside or record["path"] in skip:
                continue
            fact = {"kind": "caller_outside_change", "symbol": subject, "caller": caller, "caller_file": record["path"],
                    "resolution": call["resolution"], "line": call.get("line"),
                    "old_signature_hash": old.get("signature_hash")}
            if new is None:
                fact["removed"] = True
            else:
                fact["new_signature_hash"] = new.get("signature_hash")
            facts.append(fact)
    return facts


def caller_facts(base_map: dict[str, Any], changed_map: dict[str, Any], changed: set[str]) -> list[dict[str, Any]]:
    tests = _test_files(base_map, changed_map)
    before, after = _symbols(base_map, tests), _symbols(changed_map, tests)
    every_after = {record["id"]: record for record in changed_map.get("symbols", [])}
    moved = {key: (before[key], after[key]) for key in before.keys() & after.keys()
             if before[key].get("signature_hash") != after[key].get("signature_hash")}
    unknown = unparsed_files(base_map, changed_map)
    removed = {key: (before[key], None) for key in before.keys() - after.keys() if before[key]["path"] not in unknown}
    # A removed symbol has no callee in the changed map; its base callers that still exist unchanged are broken.
    return _caller_facts(moved, _callers(changed_map.get("calls", []), set(moved)), every_after, changed, tests) + \
        _caller_facts(removed, _callers(base_map.get("calls", []), set(removed)), every_after, changed, tests)


def changed_symbols(base_map: dict[str, Any], changed_map: dict[str, Any]) -> list[str]:
    tests = _test_files(base_map, changed_map)
    before, after = _symbols(base_map, tests), _symbols(changed_map, tests)
    return sorted(key for key, record in after.items()
                  if key not in before or before[key].get("content_hash") != record.get("content_hash"))


def _reach(changed_map: dict[str, Any], subjects: list[str]) -> dict[str, dict[str, set[str]]]:
    wanted = set(subjects)
    found: dict[str, dict[str, set[str]]] = {key: defaultdict(set) for key in subjects}
    kinds = {record["id"]: record.get("kind") for record in changed_map.get("symbols", [])}
    classes = {key for key in subjects if kinds.get(key) == "class"}
    for edge in changed_map.get("test_edges", []):
        symbol = edge.get("symbol") or ""
        if symbol in wanted:
            found[symbol][edge["test"]].add(edge.get("source") or "static")
        # A class changes whenever one of its methods does; a test reaching a method reaches that class change too.
        owner = symbol.rsplit(".", 1)[0] if "#" in symbol and "." in symbol.split("#", 1)[1] else None
        if owner in classes:
            found[owner][edge["test"]].add(edge.get("source") or "static")
    return found


# Parameters may contain "::" themselves, so the id is cut at the first bracket after the file part.
def base_test_id(test: str) -> str:
    start = test.find("::")
    bracket = test.find("[", start) if start >= 0 else -1
    return test[:bracket] if bracket > 0 and test.endswith("]") else test


def test_facts(changed_map: dict[str, Any], subjects: list[str], ran_tests: list[str] | None) -> list[dict[str, Any]]:
    reach = _reach(changed_map, subjects)
    facts: list[dict[str, Any]] = []
    missed: dict[str, set[str]] = defaultdict(set)
    ran = None if ran_tests is None else {base_test_id(test) for test in ran_tests} | set(ran_tests)
    for symbol in subjects:
        if not reach[symbol]:
            facts.append({"kind": "untested_change", "symbol": symbol})
        for test, sources in sorted(reach[symbol].items()):
            facts.append({"kind": "reaching_test", "symbol": symbol, "test": test, "sources": sorted(sources)})
            if ran is not None and test not in ran:
                missed[test].add(symbol)
    facts += [{"kind": "reaching_test_not_run", "test": test, "symbols": sorted(symbols)}
              for test, symbols in sorted(missed.items())]
    return facts


__all__ = ["base_test_id", "caller_facts", "changed_symbols", "files_changed", "test_facts",
           "unparsed_files"]
