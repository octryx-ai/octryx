"""Links the parsed Python files into the map's sections: resolved imports, calls, FastAPI routes, pytest and unittest
tests with their static edges."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from ..schema import symbol_id
from . import fastapi_mount, pytest_rules
from .modules import Resolver, module_names
from .resolve import CallResolver, top_level

IMPORT_FIELDS = ("file", "line", "scope", "module", "name", "alias", "level", "text")


def _resolver(parsed: dict[str, dict[str, Any]], symbols: dict[str, dict[str, Any]], root_name: str) -> Resolver:
    defs: dict[str, dict[str, str]] = {}
    for record in sorted(symbols.values(), key=lambda item: item["id"]):
        if top_level(record):
            defs.setdefault(record["path"], {})[record["name"]] = record["id"]
    return Resolver(module_names(sorted(parsed), root_name), set(symbols),
                    {path: item.get("imports", []) for path, item in parsed.items()}, defs,
                    {path: set(item.get("facts", {}).get("names", [])) for path, item in parsed.items()})


def _calls(parsed: dict[str, dict[str, Any]], calls: CallResolver) -> tuple[list[dict], dict[str, set[str]]]:
    found, reached = [], {}
    for path, item in sorted(parsed.items()):
        facts = item.get("facts", {})
        for fact in facts.get("calls", []):
            resolved = calls.resolve(symbol_id(path, fact["caller"]), fact["line"], fact["text"])
            if resolved is None:
                continue
            found.append(resolved)
            if resolved["resolution"] == "resolved":
                reached.setdefault(resolved["caller"], set()).add(resolved["callee"])
        for fact in facts.get("refs", []):
            symbol = calls.reference(symbol_id(path, fact["caller"]), fact["text"])
            if symbol:
                reached.setdefault(symbol_id(path, fact["caller"]), set()).add(symbol)
    return found, reached


def link(parsed: dict[str, dict[str, Any]], root_name: str,
         is_test: Callable[[str], bool]) -> dict[str, list[dict[str, Any]]]:
    symbols = {record["id"]: record for item in parsed.values() for record in item.get("symbols", [])}
    resolver = _resolver(parsed, symbols, root_name)
    imports = [{**{key: record[key] for key in IMPORT_FIELDS}, **resolver.resolve_import(path, record)}
               for path, item in sorted(parsed.items()) for record in item.get("imports", [])]
    calls, reached = _calls(parsed, CallResolver(resolver, symbols))
    routes = fastapi_mount.mount({path: item["facts"]["fastapi"] for path, item in parsed.items()
                                  if "fastapi" in item.get("facts", {})}, resolver)
    tests = [record for path, item in sorted(parsed.items())
             for record in pytest_rules.records_for(path, item.get("facts", {}).get("tests", []))]
    edges = pytest_rules.static_edges(tests, reached, symbols, {path for path in parsed if is_test(path)})
    return {"imports": imports, "calls": calls, **routes, "test_edges": edges,
            "tests": [{key: value for key, value in record.items() if key != "params"} for record in tests]}


__all__ = ["IMPORT_FIELDS", "link"]
