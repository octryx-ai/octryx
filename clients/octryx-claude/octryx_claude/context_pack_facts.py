"""The facts a context pack is ranked from, cached by the app folder's fingerprint: by default the ast-grep structure
and FastAPI routes; with the `context_pack_source` setting "map", the code map's where a map adapter claims files."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any

from . import context_pack_map as pack_map
from . import context_pack_map_cache as map_cache
from . import context_pack_structure as pack_structure
from .codemap.registry import ADAPTERS
from .context_pack_languages import EXTENSIONS
from .context_pack_routes import Route, fastapi_routes
from .context_pack_structure import Structure, read_structure
from .state import read_json

CACHE_DIR = "context-pack"
SHOWN_FILE = "shown.json"
CACHE_VERSION = 2
KEEP_CACHED = 8
CODE_MAP, AST_GREP = "code_map", "ast_grep"
SOURCE_SETTING = "context_pack_source"  # in the launcher's config.json
SOURCE_ENV = "OCTRYX_CONTEXT_PACK_SOURCE"  # overrides the setting, same values
SOURCES = {"ast-grep": AST_GREP, "map": CODE_MAP}
DEFAULT_SOURCE = "ast-grep"


class SourceSettingError(ValueError):
    pass


@dataclass
class Facts:
    structure: Structure
    routes: list[Route]
    key: str
    cached: bool
    source: str
    code_map: pack_map.MapFacts | None = None


# An unknown value is refused, never read as either source: the caller reports it and sends no pack.
def pack_source(state_root: Path) -> str:
    raw = os.environ.get(SOURCE_ENV)
    origin = SOURCE_ENV
    if raw is None:
        raw, origin = read_json(state_root / "config.json").get(SOURCE_SETTING, DEFAULT_SOURCE), SOURCE_SETTING
    if not isinstance(raw, str) or raw not in SOURCES:
        raise SourceSettingError(f"{origin}={raw!r} is not one of {', '.join(sorted(SOURCES))}")
    return SOURCES[raw]


def _git(root: str, *args: str) -> bytes:
    try:
        out = subprocess.run(["git", "-C", root, *args], capture_output=True, timeout=10, check=False)
    except (OSError, subprocess.SubprocessError):
        return b""
    return out.stdout if out.returncode == 0 else b""


def fingerprint(root: str, app_folder: str) -> str:
    folder = app_folder.strip("/") or "."
    digest = hashlib.sha256(_git(root, "rev-parse", f"HEAD:{folder}" if folder != "." else "HEAD^{tree}"))
    for entry in _git(root, "status", "--porcelain=v1", "-z", "--untracked-files=all", "--", folder).split(b"\0"):
        name = entry[3:].decode("utf-8", "replace")
        digest.update(entry)
        try:
            stat = (Path(root) / name).stat()
            digest.update(f"{stat.st_mtime_ns}:{stat.st_size}".encode())
        except OSError:
            continue
    return digest.hexdigest()[:24]


# Tracked and new files (not ignored ones): the pack also knows what the run already added.
def _files(root: str, app_folder: str) -> list[str]:
    listed = _git(root, "ls-files", "-z", "-co", "--exclude-standard", "--", app_folder.strip("/") or ".")
    return sorted({name for name in listed.decode("utf-8", "replace").split("\0") if name})


def _app_root(root: str, app_folder: str) -> Path:
    return Path(root) / (app_folder.strip("/") or ".")


def _cache_file(state_root: Path, source: str, key: str) -> Path:
    return state_root / CACHE_DIR / f"{source}-{key}.json"


def _cached(state_root: Path, source: str, key: str) -> Facts | None:
    try:
        data = json.loads(_cache_file(state_root, source, key).read_text(encoding="utf-8"))
        if data.get("version") != CACHE_VERSION:
            return None
        found = Facts(Structure.from_json(data["structure"]), [tuple(item) for item in data["routes"]], key, True,
                      str(data["source"]))
        if data.get("map_facts"):
            found.code_map = pack_map.MapFacts.from_json(data["map_facts"])
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None
    return found


def _store(state_root: Path, source: str, found: Facts) -> None:
    folder = state_root / CACHE_DIR
    try:
        folder.mkdir(parents=True, exist_ok=True)
        _cache_file(state_root, source, found.key).write_text(json.dumps({
            "version": CACHE_VERSION, "structure": found.structure.to_json(), "routes": found.routes,
            "source": found.source, "map_facts": found.code_map.to_json() if found.code_map else None}),
            encoding="utf-8")
        cached = [path for path in folder.glob("*.json") if path.name != SHOWN_FILE]
        for old in sorted(cached, key=lambda path: path.stat().st_mtime)[:-KEEP_CACHED]:
            old.unlink(missing_ok=True)
    except OSError:
        pass


def _adapted(relative: str) -> bool:
    return any(adapter.matches(relative) for adapter in ADAPTERS)


def _merge(structure: Structure, other: Structure) -> Structure:
    structure.definitions += other.definitions
    structure.calls += other.calls
    structure.imports += other.imports
    structure.cut = structure.cut or other.cut
    return structure


def _map_facts(code_map: dict[str, Any], app_folder: str,
               files: list[str]) -> tuple[Structure, list[Route], pack_map.MapFacts] | None:
    prefix = pack_map.prefix_of(app_folder)
    if not pack_map.claimed(code_map, prefix) or not code_map.get("symbols"):
        return None
    structure, routes = pack_map.structure_of(code_map, prefix, files)
    return structure, routes, pack_map.facts(code_map, prefix)


# A map whose records are broken is deleted and built once more; a second failure leaves the app to ast-grep.
def _from_map(state_root: Path, root: str, app_folder: str, key: str, files: list[str]) -> tuple[Facts | None, str]:
    started = time.monotonic()
    budget = pack_structure.SCAN_TIMEOUT
    app_root = _app_root(root, app_folder)
    for _attempt in range(2):
        code_map, status = map_cache.obtain(state_root, app_root, budget - (time.monotonic() - started))
        if code_map is None:
            return None, status
        try:
            found = _map_facts(code_map, app_folder, files)
            break
        except (KeyError, TypeError, AttributeError):
            map_cache.discard(state_root, app_root, code_map)
    else:
        return None, "broken"
    if found is None:
        return None, "empty"
    structure, routes, map_facts = found
    prefix = map_facts.prefix
    # What no map adapter claims (another language) keeps the ast-grep structure beside the map's.
    others = [name for name in files if PurePosixPath(name).suffix.lower() in EXTENSIONS
              and not _adapted(name.removeprefix(prefix))]
    if others:
        left = budget - (time.monotonic() - started)
        structure = _merge(structure, read_structure(root, others, timeout=left) if left > 0
                           else Structure(cut=True))
    facts = Facts(structure, routes, key, False, CODE_MAP, map_facts)
    _store(state_root, CODE_MAP, facts)
    return facts, status


def read_facts(state_root: Path, root: str, app_folder: str) -> Facts:
    source = pack_source(state_root)
    key = fingerprint(root, app_folder)
    found = _cached(state_root, source, key)
    if found is not None:
        return found
    files = _files(root, app_folder)
    prefix = pack_map.prefix_of(app_folder)
    status = ""
    if source == CODE_MAP and any(_adapted(name.removeprefix(prefix)) for name in files):
        found, status = _from_map(state_root, root, app_folder, key, files)
        if found is not None:
            return found
    # A map past the budget keeps building in the background; this turn gets the ast-grep pack with its own budget,
    # marked cut and not cached, so the next turn takes the map.
    found = Facts(read_structure(root, files), fastapi_routes(root, files), key, False, AST_GREP)
    if status == "timeout":
        found.structure.cut = True
    else:
        _store(state_root, source, found)
    return found


__all__ = ["AST_GREP", "CACHE_DIR", "CODE_MAP", "SHOWN_FILE", "SOURCES", "SOURCE_ENV", "SOURCE_SETTING", "Facts",
           "SourceSettingError", "fingerprint", "pack_source", "read_facts"]
