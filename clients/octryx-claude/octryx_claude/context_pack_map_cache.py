"""The context pack's code maps in the state folder: `code-map/<fingerprint>.json` in canonical bytes, an index of
the newest maps of the recently used app folders, and one build per folder bounded by the pack's scan budget."""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

from .codemap import build_map, dump
from .codemap import files as map_files

MAP_DIR = "code-map"
INDEX_FILE = "folders.json"
KEEP_MAPS = 3  # per app folder: the newest is the next build's `previous`
KEEP_FOLDERS = 8  # item worktrees come and go; the least recently used folders' maps are deleted
_LOCK = threading.Lock()
_RUNNING: dict[str, tuple[threading.Thread, dict[str, Any]]] = {}  # folder key -> the build in flight


def _write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=path.parent, prefix=".", suffix=".tmp")
    try:
        with os.fdopen(handle, "wb") as out:
            out.write(data)
        os.replace(temporary, path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise


def folder_key(app_root: Path) -> str:
    return hashlib.sha256(str(app_root.resolve()).encode("utf-8")).hexdigest()[:24]


def _index(state_root: Path) -> dict[str, dict[str, Any]]:
    try:
        data = json.loads((state_root / MAP_DIR / INDEX_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {str(key): {"path": str(entry["path"]), "used": float(entry["used"]),
                       "maps": [str(item) for item in entry["maps"]]}
            for key, entry in data.items() if isinstance(entry, dict) and {"path", "used", "maps"} <= set(entry)
            and isinstance(entry["maps"], list)}


def _save(state_root: Path, index: dict[str, dict[str, Any]]) -> None:
    folder = state_root / MAP_DIR
    live = {key: entry for key, entry in index.items() if Path(entry["path"]).is_dir()}
    kept = dict(sorted(live.items(), key=lambda item: (-item[1]["used"], item[0]))[:KEEP_FOLDERS])
    _write(folder / INDEX_FILE, json.dumps(kept, sort_keys=True).encode("utf-8"))
    maps = {item for entry in kept.values() for item in entry["maps"]}
    for old in folder.glob("*.json"):
        if old.name != INDEX_FILE and old.stem not in maps:
            old.unlink(missing_ok=True)


def _entry(index: dict[str, dict[str, Any]], app_root: Path) -> dict[str, Any]:
    entry = index.setdefault(folder_key(app_root), {"path": str(app_root.resolve()), "maps": []})
    entry["used"] = time.time()
    return entry


def load(state_root: Path, key: str) -> dict[str, Any] | None:
    try:
        data = json.loads((state_root / MAP_DIR / f"{key}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) and isinstance(data.get("symbols"), list) else None


def store(state_root: Path, app_root: Path, code_map: dict[str, Any]) -> None:
    key = str(code_map["fingerprint"])
    with _LOCK:
        try:
            _write(state_root / MAP_DIR / f"{key}.json", dump(code_map))
            index = _index(state_root)
            entry = _entry(index, app_root)
            entry["maps"] = [*(item for item in entry["maps"] if item != key), key][-KEEP_MAPS:]
            _save(state_root, index)
        except OSError:
            pass


def _touch(state_root: Path, app_root: Path) -> None:
    with _LOCK:
        try:
            index = _index(state_root)
            _entry(index, app_root)
            _save(state_root, index)
        except OSError:
            pass


# A map that reads as JSON but whose records are broken is deleted, so the next build replaces it.
def discard(state_root: Path, app_root: Path, code_map: dict[str, Any]) -> None:
    keys = {str(code_map.get("fingerprint") or "")}
    if map_files.in_git_work_tree(app_root):
        keys.add(map_files.fingerprint(app_root, "git", {}))
    with _LOCK:
        for key in keys - {""}:
            (state_root / MAP_DIR / f"{key}.json").unlink(missing_ok=True)


def newest(state_root: Path, app_root: Path) -> dict[str, Any] | None:
    for key in reversed(_index(state_root).get(folder_key(app_root), {}).get("maps", [])):
        found = load(state_root, key)
        if found is not None:
            return found
    return None


# In a work tree the map's fingerprint needs only git and the changed files, so an unchanged folder is not re-read.
def _current(state_root: Path, app_root: Path) -> dict[str, Any] | None:
    if not map_files.in_git_work_tree(app_root):
        return None
    return load(state_root, map_files.fingerprint(app_root, "git", {}))


def _start(state_root: Path, app_root: Path, key: str) -> tuple[threading.Thread, dict[str, Any]]:
    previous = newest(state_root, app_root)
    box: dict[str, Any] = {}

    # A build past the budget still finishes in the background and lands in the cache for the next turn.
    def run() -> None:
        try:
            box["map"] = build_map(app_root, previous=previous)
        except Exception as error:  # noqa: BLE001 - the pack falls back to the ast-grep structure
            box["error"] = error
        else:
            store(state_root, app_root, box["map"])
        finally:
            with _LOCK:
                _RUNNING.pop(key, None)

    worker = threading.Thread(target=run, name="context-pack-map", daemon=True)
    _RUNNING[key] = (worker, box)
    worker.start()
    return worker, box


# One build per app folder: a turn that finds one running waits for it within its own budget and never starts a
# second; when it ends in time, a work tree whose files changed meanwhile gets a fresh, incremental build.
def obtain(state_root: Path, app_root: Path, timeout: float) -> tuple[dict[str, Any] | None, str]:
    deadline = time.monotonic() + timeout
    key = folder_key(app_root)
    joined = False
    while True:
        found = _current(state_root, app_root)
        if found is not None:
            _touch(state_root, app_root)
            return found, "cached"
        with _LOCK:
            running = _RUNNING.get(key)
            own = running is None
            worker, box = _start(state_root, app_root, key) if own else running
        worker.join(max(0.0, deadline - time.monotonic()))
        if worker.is_alive():
            return None, "timeout"
        if own or joined or not map_files.in_git_work_tree(app_root):
            return box.get("map"), ("built" if "map" in box else "error")
        joined = True


__all__ = ["KEEP_FOLDERS", "KEEP_MAPS", "MAP_DIR", "discard", "folder_key", "load", "newest", "obtain", "store"]
