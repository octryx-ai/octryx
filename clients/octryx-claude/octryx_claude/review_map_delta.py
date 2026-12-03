"""The code-map delta a writing phase's change carries to the independent review, behind the `review_map_facts`
setting (on by default): facts between the base commit's map and the working tree's, or a skipped state."""

from __future__ import annotations

import logging
import os
import shutil
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

from . import context_pack_map_cache as map_cache
from .codemap import build_map, dump
from .codemap.delta import MAX_FACTS_PER_KIND, delta
from .review_map_base import BaseTreeError, git_lines, write_base_tree
from .state import read_json

logger = logging.getLogger(__name__)

SETTING = "review_map_facts"  # in the launcher's config.json
SETTING_ENV = "OCTRYX_REVIEW_MAP_FACTS"  # overrides the setting, same values
VALUES = ("off", "on")
DEFAULT = "on"
BUDGET_SECONDS = 60.0  # both maps and the delta; the Stop hook has 240 s in all (launch_settings.STOP_HOOK_TIMEOUT)
MAX_DELTA_BYTES = 65_536  # the platform takes the same (octryx/map_delta.MAX_DELTA_BYTES)
SCRATCH_DIR = "review-map"
STALE_SCRATCH_SECONDS = 3600


class SettingError(ValueError):
    pass


# An unknown value is refused, never read as on or off: the caller reports it and sends no facts.
def enabled(state_root: Path) -> bool:
    raw = os.environ.get(SETTING_ENV)
    origin = SETTING_ENV
    if raw is None:
        raw, origin = read_json(state_root / "config.json").get(SETTING, DEFAULT), SETTING
    if not isinstance(raw, str) or raw not in VALUES:
        raise SettingError(f"{origin}={raw!r} is not one of {', '.join(VALUES)}")
    return raw == "on"


def skipped(reason: str, detail: str = "") -> dict[str, Any]:
    return {"state": "skipped", "reason": reason, **({"detail": detail[:200]} if detail else {})}


def _changed_files(app_root: Path, base: str) -> list[str]:
    tracked = git_lines(app_root, "diff", "--name-only", "-z", "--relative", "--no-renames", "--no-ext-diff", base,
                        "--", ".")
    untracked = git_lines(app_root, "ls-files", "-z", "-o", "--exclude-standard", "--", ".")
    return sorted(set(tracked) | set(untracked))


def _sweep(scratch_root: Path) -> None:
    # A Stop hook that ended while a base build ran leaves its folder behind; the next one removes it.
    for old in scratch_root.glob("base-*"):
        try:
            if time.time() - old.stat().st_mtime > STALE_SCRATCH_SECONDS:
                shutil.rmtree(old, ignore_errors=True)
        except OSError:
            continue


def _base_map(state_root: Path, app_root: Path, base: str, previous: dict[str, Any],
              deadline: float) -> dict[str, Any] | None:
    scratch_root = state_root / SCRATCH_DIR
    scratch_root.mkdir(parents=True, exist_ok=True)
    _sweep(scratch_root)
    scratch = Path(tempfile.mkdtemp(prefix="base-", dir=scratch_root))
    # The folder keeps the app folder's name: the map's module names start from it.
    target = scratch / app_root.resolve().name
    box: dict[str, Any] = {}

    # Past the budget the build is left to finish in the background and its folder is removed then.
    def run() -> None:
        try:
            write_base_tree(app_root, base, target, deadline)
            box["map"] = build_map(target, previous=previous)
        except Exception as error:  # noqa: BLE001 - reported to the caller through the box
            box["error"] = error
        finally:
            shutil.rmtree(scratch, ignore_errors=True)

    worker = threading.Thread(target=run, name="review-map-base", daemon=True)
    worker.start()
    worker.join(max(0.0, deadline - time.monotonic()))
    if worker.is_alive():
        return None
    if "error" in box:
        raise box["error"]
    return box["map"]


def _fitted(base_map: dict[str, Any], changed_map: dict[str, Any], changed: list[str]) -> dict[str, Any]:
    # Fewer facts per kind until the delta fits; the delta's own cut list says how many each kind left out.
    limit = MAX_FACTS_PER_KIND
    while limit >= 1:
        result = delta(base_map, changed_map, changed_files=changed, max_facts_per_kind=limit)
        size = len(dump(result))
        if size <= MAX_DELTA_BYTES:
            return result
        limit //= 2
    return skipped("size", f"the delta has more than {MAX_DELTA_BYTES} bytes even with one fact per kind")


def compute(state_root: Path, app_root: Path, base: str, *, budget: float = BUDGET_SECONDS) -> dict[str, Any]:
    deadline = time.monotonic() + budget
    try:
        changed_map, status = map_cache.obtain(state_root, app_root, budget)
        if changed_map is None:
            return skipped("budget") if status == "timeout" else skipped("error", f"changed map: {status}")
        changed = _changed_files(app_root, base)
        base_map = _base_map(state_root, app_root, base, changed_map, deadline)
        if base_map is None or time.monotonic() > deadline:
            return skipped("budget")
        return _fitted(base_map, changed_map, changed)
    except BaseTreeError as error:
        return skipped(error.reason, error.detail)
    except Exception as error:  # noqa: BLE001 - no facts is no map section in the review, never a lost Stop
        logger.warning("review map facts not built: %s", type(error).__name__)
        return skipped("error", type(error).__name__)


def _app_folder(contract: dict[str, Any]) -> str:
    environment = dict(dict(contract.get("preparation") or {}).get("environment") or {})
    return str(environment.get("app_folder") or "").strip("/")


# Only a change with a patch gets facts: without one the review has nothing to read them against.
def attach(state_root: Path, contract: dict[str, Any] | None, root: Path, reported: dict[str, Any] | None,
           *, budget: float = BUDGET_SECONDS) -> dict[str, Any] | None:
    change = (reported or {}).get("change")
    if not isinstance(change, dict) or change.get("base_unavailable") or not str(change.get("patch") or "").strip():
        return reported
    try:
        if not enabled(state_root):
            return reported
    except SettingError as error:
        logger.warning("review map facts not built: %s", error)
        return {**reported, "code_map_delta": skipped("setting", str(error))}
    app_root = root / _app_folder(contract or {})
    if not app_root.is_dir():
        return {**reported, "code_map_delta": skipped("no_app_folder")}
    return {**reported, "code_map_delta": compute(state_root, app_root, str(change.get("base") or ""),
                                                  budget=budget)}


__all__ = ["BUDGET_SECONDS", "DEFAULT", "MAX_DELTA_BYTES", "SETTING", "SETTING_ENV", "SettingError", "VALUES",
           "attach", "compute", "enabled", "skipped"]
