from __future__ import annotations

import ast
import os
import re
import subprocess
from pathlib import Path

import pytest

from tests.guards._slop_patterns import (
    BASELINE_FILE,
    MAX_FILE_LINES,
    Counts,
    baseline_source,
    ratchet_problems,
    scanned_files,
    slop_counts,
)
from tests.guards._slop_patterns_baseline import SLOP_BASELINE
from tests.guards._support import REPO_ROOT

PLANTED = "backend/app/planted.py"
LONG_BODY = "".join(f"    x{i} = {i}\n" for i in range(61))


def _planted(root: Path, source: str) -> dict[str, Counts]:
    path = root / PLANTED
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(source, encoding="utf-8")
    return slop_counts(root, [path])


def test_slop_patterns_are_within_the_baseline() -> None:
    problems = ratchet_problems(slop_counts(REPO_ROOT, scanned_files(REPO_ROOT)), SLOP_BASELINE)
    assert not problems, "\n".join(problems)


def test_baseline_file_is_the_generated_one() -> None:
    assert BASELINE_FILE.read_text(encoding="utf-8") == baseline_source(SLOP_BASELINE)


@pytest.mark.parametrize(("source", "expected"), [
    ("def load(db, *, key):\n    return fetch(db, key=key)\n", (1, 0, 0, 0, 0)),
    ("async def load(db):\n    return await fetch(db)\n", (1, 0, 0, 0, 0)),
    ("try:\n    run()\nexcept Exception:\n    pass\n", (0, 1, 0, 0, 0)),
    ("try:\n    run()\nexcept:\n    pass\n", (0, 1, 0, 0, 0)),
    ("try:\n    run()\nexcept (ValueError, BaseException):\n    pass\n", (0, 1, 0, 0, 0)),
    ("def _load():\n    return 1\n\n\nload = _load\n", (0, 0, 1, 0, 0)),
    ("VALUE = 1\n" * 305, (0, 0, 0, 5, 0)),
    ("def build():\n" + LONG_BODY, (0, 0, 0, 0, 2)),
])
def test_mutation_planted_pattern_is_reported(tmp_path: Path, source: str, expected: Counts) -> None:
    found = _planted(tmp_path, source)
    assert found == {PLANTED: expected}
    assert ratchet_problems(found, {})


@pytest.mark.parametrize("source", [
    "def load(db, *, key):\n    return fetch(db, key=key, fresh=True)\n",
    "def load(db):\n    return fetch(db.session)\n",
    "@router.get('/x')\nasync def read(db):\n    return await handle(db)\n",
    "class Store:\n    def get(self, key):\n        return fetch(self, key)\n",
    "def ports(scheme):\n    return _PORTS.get(scheme)\n",
    "try:\n    run()\nexcept Exception:  # a broken plugin must not stop the others\n    pass\n",
    "try:\n    run()\nexcept Exception:\n    # the probe answers 'unknown' rather than failing the page\n    pass\n",
    "try:\n    run()\nexcept Exception:\n    log()\n    raise\n",
    "try:\n    run()\nexcept ValueError:\n    pass\n",
    "LIMIT = 10\nMAX_BYTES = LIMIT\n",
    "from typing import Any\nPayload = Any\n",
])
def test_mutation_clean_shapes_are_not_reported(tmp_path: Path, source: str) -> None:
    assert _planted(tmp_path, source) == {}


def test_mutation_a_grown_file_breaks_the_ratchet() -> None:
    problems = ratchet_problems({PLANTED: (0, 0, 0, 7, 0)}, {PLANTED: (0, 0, 0, 5, 0)})
    assert problems == [f"{PLANTED}: lines over 300 per file 7, baseline 5: fix the new ones"]


def test_sdk_source_size_is_checked_without_exemptions() -> None:
    files = list((REPO_ROOT / "backend").glob("*-sdk/src/**/*.py"))
    assert files
    assert not [str(p.relative_to(REPO_ROOT)) for p in files
                if len(p.read_text(encoding="utf-8").splitlines()) > MAX_FILE_LINES]


def _moved_allowances(before: dict[str, Counts], after: dict[str, Counts]) -> dict[str, Counts]:
    # Transfer a retired host path once when the provider wheel preserves its public import path.
    result = before.copy()
    for path in sorted(after.keys() - before.keys()):
        original = re.sub(r"^backend/app/connector_packs/[a-z][a-z0-9_]*/runtime/", "backend/app/", path)
        if original not in after and original in result:
            result[path] = result.pop(original)
    return result


def test_packaging_cannot_duplicate_or_increase_an_allowance() -> None:
    old = "backend/app/tools/example.py"
    new = "backend/app/connector_packs/example/runtime/tools/example.py"
    counts = (0, 1, 0, 0, 0)
    prior = {old: counts}
    assert _moved_allowances(prior, {new: counts}) == {new: counts}
    for current in (
        {new: (0, 2, 0, 0, 0)},
        {new: counts, old: counts},
        {new: counts, new.replace("/example/", "/second/"): counts},
        {new.replace("/runtime/", "/"): counts},
        {old: counts},
    ):
        base = {new: counts} if current == prior else prior
        assert any("fix the new ones" in msg for msg in ratchet_problems(current, _moved_allowances(base, current)))


def test_baseline_cannot_restore_retired_exceptions() -> None:
    ref = os.environ.get("OCTRYX_BASE_SHA")
    if not ref:
        return
    path = BASELINE_FILE.relative_to(REPO_ROOT).as_posix()
    source = subprocess.check_output(["git", "show", f"{ref}:{path}"], cwd=REPO_ROOT, text=True)
    assignment = next(node for node in ast.parse(source).body if isinstance(node, ast.AnnAssign)
                      and isinstance(node.target, ast.Name) and node.target.id == "SLOP_BASELINE")
    prior = ast.literal_eval(assignment.value)
    increases = [issue for issue in ratchet_problems(SLOP_BASELINE, _moved_allowances(prior, SLOP_BASELINE)) if "lower the baseline" not in issue]
    assert not increases, increases
