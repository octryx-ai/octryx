"""The context pack: what a run's writing phase most likely touches, built from the checkout without a model and
put in front of the phase's first prompt, the same for Claude Code and Codex (the offer's ``context_pack``)."""

from __future__ import annotations

import json
import logging
import time
from pathlib import Path
from typing import Any

from . import context_pack_map as pack_map
from .context_pack_facts import CACHE_DIR, SHOWN_FILE, SourceSettingError, fingerprint, read_facts
from .context_pack_map import MapFacts
from .context_pack_match import callers, tests_for
from .context_pack_rank import Ranking, rank
from .context_pack_routes import Route
from .context_pack_structure import Structure

MAX_CHARS = 3000
MAX_SYMBOLS, MAX_CALLERS, MAX_ROUTES, MAX_TESTS, MAX_FILES = 8, 3, 6, 6, 10
KEEP_SHOWN = 200
EVENT_KIND = "context_pack"
FOLLOWS = "Your task follows."
TESTS_HEAD = {False: "Tests that match the item or import these symbols:",
              True: "Tests that match the item or reach these symbols:"}  # by ast-grep or the map

logger = logging.getLogger(__name__)

Row = tuple[str, list[str]]  # a rendered line and the repo-relative paths it names


def _symbol_row(structure: Structure, code_map: MapFacts | None, file: str, name: str, line: int) -> Row:
    symbol = code_map.id_of(file, name, line) if code_map else None
    if symbol is not None:
        found = [(call_file, call_line, f" `{inside}`" + (" (by name only)" if how == "name_only" else ""))
                 for call_file, call_line, inside, how in pack_map.callers(code_map, symbol, MAX_CALLERS)]
    else:
        found = [(call_file, call_line, f" `{inside}`" if inside else "")
                 for call_file, call_line, inside in callers(structure, file, name, MAX_CALLERS)]
    text = f"- `{name}` {file}:{line}"
    if found:
        text += "; called from " + ", ".join(f"{call_file}:{call_line}{label}" for call_file, call_line, label in found)
    return text, [file, *(call_file for call_file, _line, _label in found)]


def _route_row(route: Route) -> Row:
    file, line, method, path, handler, guards, *known = route
    guarded = f" [dependencies: {', '.join(guards)}]" if guards else " [no dependencies]"
    path = path if not known or known[0] else f"{path} (full path unknown)"
    return f"- {method} {path} -> `{handler}` {file}:{line}{guarded}", [file]


def _tests(structure: Structure, code_map: MapFacts | None, ranking: Ranking) -> list[str]:
    found = list(ranking.tests)
    for _score, file, name, line in ranking.symbols:
        symbol = code_map.id_of(file, name, line) if code_map else None
        reached = pack_map.tests(code_map, [symbol]) if symbol else tests_for(structure, file, name)
        # A test file the item's words already listed stands for its test functions.
        found += [test for test in reached if test.partition("::")[0] not in ranking.tests]
    return list(dict.fromkeys(found))[:MAX_TESTS]


def _sections(structure: Structure, routes: list[Route], ranking: Ranking,
              code_map: MapFacts | None) -> list[tuple[str, list[Row]]]:
    chosen = {(file, name) for _score, file, name, _line in ranking.symbols}
    shown_routes = [route for route in routes if (route[0], route[4]) in chosen][:MAX_ROUTES]
    return [("Likely affected symbols (name, definition, call sites):",
             [_symbol_row(structure, code_map, file, name, line) for _score, file, name, line in ranking.symbols]),
            ("Routes they serve (method, path, handler, the dependencies that guard it):",
             [_route_row(route) for route in shown_routes]),
            (TESTS_HEAD[code_map is not None],
             [(f"- {test}", [test.partition("::")[0]]) for test in _tests(structure, code_map, ranking)]),
            ("Files:", [(f"- {file}" + (f" ({why})" if why else ""), [file]) for _score, file, why in ranking.files])]


def _confident(ranking: Ranking, code_map: MapFacts | None) -> bool:
    if not ranking.confident or not (ranking.symbols or ranking.files or ranking.tests):
        return False
    if code_map is None:
        return True
    symbols = [code_map.id_of(file, name, line) for _score, file, name, line in ranking.symbols]
    return pack_map.supported(code_map, symbols, ranking.named)


def render(item: dict[str, Any], structure: Structure, routes: list[Route],
           code_map: MapFacts | None = None) -> tuple[str, dict[str, Any]]:
    ranking = rank(structure, routes, item, {"symbols": MAX_SYMBOLS, "files": MAX_FILES},
                   route_tails=code_map is not None)
    if not _confident(ranking, code_map):
        # A weak match sends nothing: a pack that misses the target costs reads and tokens.
        return "", {"symbols": 0, "routes": 0, "tests": 0, "files": 0, "cut": int(structure.cut), "confident": 0,
                    "paths": []}
    sections = _sections(structure, routes, ranking, code_map)
    rows: list[Row] = [("Context pack (built from the checkout by a script, not a model; read a file before you "
                        "change it; the test and lint commands are in your phase brief):", [])]
    for head, found in sections:
        if found:
            rows += [(head, []), *found]
    text, cut, paths = "", False, set()
    for line, named in rows:
        if len(text) + len(line) + 1 > MAX_CHARS:
            cut = True
            break
        text += line + "\n"
        paths.update(named)
    stats = {"symbols": len(ranking.symbols), "routes": len(sections[1][1]), "tests": len(sections[2][1]),
             "files": len(ranking.files), "cut": int(cut or structure.cut), "confident": 1, "paths": sorted(paths)}
    return text.rstrip("\n"), stats


def _first_time(state_root: Path, key: str) -> bool:
    path = state_root / CACHE_DIR / SHOWN_FILE
    try:
        shown = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        shown = {}
    if not isinstance(shown, dict):
        shown = {}
    if key in shown:
        return False
    shown[key] = int(time.time())
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(dict(sorted(shown.items(), key=lambda item: item[1])[-KEEP_SHOWN:])),
                        encoding="utf-8")
    except OSError:
        pass
    return True


def build(state_root: Path, folder: str, request: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    started = time.monotonic()
    app_folder = str(request.get("app_folder") or ".")
    try:
        facts = read_facts(state_root, folder, app_folder)
    except SourceSettingError as error:
        logger.warning("context pack not built: %s", error)
        return "", {"kind": EVENT_KIND, "phase": str(request.get("phase") or ""), "error": "setting",
                    "detail": str(error)}
    structure, routes = facts.structure, facts.routes
    text, stats = render(dict(request.get("item") or {}), structure, routes, facts.code_map)
    event = {"kind": EVENT_KIND, "phase": str(request.get("phase") or ""), "fingerprint": facts.key,
             "cached": facts.cached, "source": facts.source, "indexed_files": len(structure.files),
             "definitions": len(structure.definitions), "fastapi_routes": len(routes), "chars": len(text),
             "ms": int((time.monotonic() - started) * 1000), **stats, "text": text}
    return text, event


def with_context_pack(state_root: Path, offer: dict[str, Any], session_key: str) -> tuple[str, dict[str, Any] | None]:
    request = offer.get("context_pack")
    prompt = str(offer.get("prompt") or "")
    if not isinstance(request, dict) or not offer.get("folder"):
        return prompt, None
    if not _first_time(state_root, f"{offer.get('workflow_run')}:{request.get('phase')}:{session_key}"):
        return prompt, None
    try:
        text, event = build(state_root, str(offer["folder"]), request)
    except Exception as error:  # noqa: BLE001 - the turn runs without a pack, and the event says why
        return prompt, {"kind": EVENT_KIND, "phase": str(request.get("phase") or ""), "error": type(error).__name__}
    return (f"{text}\n\n{FOLLOWS}\n\n{prompt}" if text else prompt), event


__all__ = ["EVENT_KIND", "build", "fingerprint", "render", "with_context_pack"]
