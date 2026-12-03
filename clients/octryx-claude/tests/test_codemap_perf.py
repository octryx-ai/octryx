"""The code map's budget on the Octryx backend itself: a full build under 30 s, an unchanged rebuild under 3 s.
Runs only with OCTRYX_MAP_PERF=1, so the normal suite stays fast."""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

import pytest

from octryx_claude.codemap import build_map, dump

BACKEND_APP = Path(__file__).resolve().parents[3] / "backend" / "app"
FULL_SECONDS = 30.0
INCREMENTAL_SECONDS = 3.0

pytestmark = pytest.mark.skipif(os.environ.get("OCTRYX_MAP_PERF") != "1" or not BACKEND_APP.is_dir(),
                                reason="set OCTRYX_MAP_PERF=1 in a checkout with backend/app")


def test_the_backend_map_builds_within_the_budget_and_an_unchanged_rebuild_reuses_it():
    started = time.monotonic()
    full = build_map(BACKEND_APP)
    full_seconds = time.monotonic() - started
    previous = json.loads(dump(full))
    started = time.monotonic()
    again = build_map(BACKEND_APP, previous=previous)
    incremental_seconds = time.monotonic() - started
    print(f"code map of {len(full['files'])} files, {len(full['symbols'])} symbols: full {full_seconds:.2f} s, "
          f"unchanged {incremental_seconds:.2f} s")
    assert dump(again) == dump(full)
    assert full_seconds < FULL_SECONDS
    assert incremental_seconds < INCREMENTAL_SECONDS
