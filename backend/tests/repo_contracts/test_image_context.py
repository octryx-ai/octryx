from __future__ import annotations

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]


def _ignore_lines() -> list[str]:
    return [line.strip() for line in (REPO_ROOT / ".dockerignore").read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.startswith("#")]


def test_the_image_context_leaves_out_tests_and_the_eval_harnesses():
    lines = _ignore_lines()
    assert "COPY backend/ ./" in (REPO_ROOT / "Dockerfile").read_text(encoding="utf-8"), "only the ignore file keeps tests out"
    assert lines[0] == "*" and "backend/tests/" in lines
    assert lines.index("backend/tests/") > lines.index("!backend/**"), "a later line wins over the whitelist"
    assert not [line for line in lines if line.startswith("!") and line[1:].startswith(("tools", "backend/tests"))]
