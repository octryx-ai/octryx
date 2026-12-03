"""The context pack's facts from the code map: definitions and routes for the ranking, resolved callers, the tests that
reach a symbol and the evidence the gate weighs, with the map's paths made relative to the checkout."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .context_pack_routes import Route
from .context_pack_structure import Structure

CALLER_ORDER = {"resolved": 0, "name_only": 1}  # ambiguous calls name no callee and are never shown
SYMBOL_FIELDS = ("path", "name", "qualname", "line")
GUARD_ORDER = {"mount": 0, "app": 1, "include": 2, "router": 3, "decorator": 4, "parameter": 5}  # outermost first


@dataclass
class MapFacts:
    prefix: str = ""
    by_place: dict[tuple[str, str, int], str] = field(default_factory=dict)  # (file, name, line) -> symbol id
    symbols: dict[str, dict[str, Any]] = field(default_factory=dict)
    callers: dict[str, list[dict[str, Any]]] = field(default_factory=dict)  # callee id -> calls
    tests: dict[str, list[dict[str, Any]]] = field(default_factory=dict)  # symbol id -> test edges
    linked: set[str] = field(default_factory=set)  # ids with a resolved call in or out, or a test edge
    test_files: set[str] = field(default_factory=set)  # map-relative, by the claiming adapter's test rule

    def path(self, relative: str) -> str:
        return self.prefix + relative

    def id_of(self, file: str, name: str, line: int) -> str | None:
        return self.by_place.get((file, name, line))

    # The pack cache keeps these few fields, so a cached pack does not read the whole map again.
    def to_json(self) -> dict[str, Any]:
        return {"prefix": self.prefix, "symbols": self.symbols, "callers": self.callers, "tests": self.tests,
                "linked": sorted(self.linked), "test_files": sorted(self.test_files)}

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> MapFacts:
        found = cls(str(data["prefix"]), {}, dict(data["symbols"]), dict(data["callers"]), dict(data["tests"]),
                    set(data["linked"]), set(data["test_files"]))
        found.index()
        return found

    def index(self) -> None:
        self.by_place = {(self.prefix + record["path"], record["name"], record["line"]): symbol
                         for symbol, record in self.symbols.items()}


def prefix_of(app_folder: str) -> str:
    folder = app_folder.strip("/")
    return "" if folder in ("", ".") else folder + "/"


def facts(code_map: dict[str, Any], prefix: str) -> MapFacts:
    found = MapFacts(prefix=prefix, test_files={record["path"] for record in code_map.get("files", [])
                                                if record.get("role") == "test"})
    found.symbols = {record["id"]: {key: record[key] for key in SYMBOL_FIELDS}
                     for record in code_map.get("symbols", [])}
    for call in code_map.get("calls", []):
        if call.get("resolution") in CALLER_ORDER and call.get("callee"):
            found.callers.setdefault(call["callee"], []).append(
                {key: call[key] for key in ("caller", "line", "resolution")})
        if call.get("resolution") == "resolved":
            found.linked.update((call["caller"], call["callee"]))
    for edge in code_map.get("test_edges", []):
        found.tests.setdefault(edge["symbol"], []).append({key: edge[key] for key in ("test", "source")})
        found.linked.add(edge["symbol"])
    found.index()
    return found


# An unmounted route's mount entry says no app in the map reaches it, so its guards are unknown, never "none".
def _guard(entry: dict[str, Any]) -> str:
    if entry.get("symbol"):
        return str(entry["symbol"]).partition("#")[2]
    if entry.get("via") == "mount":
        return f"unknown: {entry.get('unknown') or 'not mounted'}"
    return f"{entry.get('unknown') or '?'} (unknown)"


def _route(record: dict[str, Any], symbols: dict[str, dict[str, Any]], prefix: str) -> Route | None:
    handler = symbols.get(record.get("handler") or "")
    if handler is None:
        return None
    auth = sorted(record.get("auth", []), key=lambda entry: GUARD_ORDER.get(entry.get("via"), len(GUARD_ORDER)))
    guards = list(dict.fromkeys(_guard(entry) for entry in auth))
    return (prefix + record["file"], handler["line"], record["method"], record["path"], handler["name"], guards,
            bool(record.get("path_known", True)))


def claimed(code_map: dict[str, Any], prefix: str) -> set[str]:
    return {prefix + record["path"] for record in code_map.get("files", []) if record.get("adapter")}


def structure_of(code_map: dict[str, Any], prefix: str, files: list[str]) -> tuple[Structure, list[Route]]:
    structure = Structure(files=list(files), cut=bool(code_map.get("cut")))
    structure.definitions = [(prefix + record["path"], record["name"], record["line"], record["end_line"])
                             for record in code_map.get("symbols", [])]
    # The ranking follows only test files' imports, as with the ast-grep structure.
    tests = {record["path"] for record in code_map.get("files", []) if record.get("role") == "test"}
    structure.imports = [(prefix + record["file"], " ".join(str(record["text"]).split())[:200])
                         for record in code_map.get("imports", []) if record["file"] in tests]
    symbols = {record["id"]: record for record in code_map.get("symbols", [])}
    routes = [found for record in code_map.get("routes", []) if (found := _route(record, symbols, prefix))]
    return structure, routes


def callers(map_facts: MapFacts, symbol: str, limit: int) -> list[tuple[str, int, str, str]]:
    own = map_facts.symbols.get(symbol, {}).get("path", "")
    found = []
    for call in map_facts.callers.get(symbol, []):
        caller = map_facts.symbols.get(call["caller"])
        if caller is None or call["caller"] == symbol or caller["path"] in map_facts.test_files:
            continue
        found.append((CALLER_ORDER[call["resolution"]], caller["path"] != own, map_facts.path(caller["path"]),
                      call["line"], caller["qualname"], call["resolution"]))
    return [(file, line, inside, how) for _order, _other, file, line, inside, how in sorted(found)][:limit]


# A coverage edge saw the test run reach the symbol; a static one only says the test's code names it.
def tests(map_facts: MapFacts, symbols: list[str]) -> list[str]:
    found: list[str] = []
    for symbol in symbols:
        edges = map_facts.tests.get(symbol, [])
        covered = [edge for edge in edges if edge.get("source") == "coverage"]
        found += sorted(map_facts.path(edge["test"]) for edge in covered or edges)
    return list(dict.fromkeys(found))


# The resolution gate: a words-only pack (the item names no identifier, route or file) with map symbols is sent only
# when one of them has resolved evidence, a resolved call in or out or a test edge; name-only links alone are guesses.
# Symbols outside the map (another language) answer to the ast-grep rule in the ranking, never for the map's ones.
def supported(map_facts: MapFacts, symbols: list[str | None], named: bool) -> bool:
    mapped = [symbol for symbol in symbols if symbol is not None]
    if named or (symbols and not mapped):
        return True
    return any(symbol in map_facts.linked for symbol in mapped)


__all__ = ["MapFacts", "callers", "claimed", "facts", "prefix_of", "structure_of", "supported", "tests"]
