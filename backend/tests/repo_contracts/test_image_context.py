from __future__ import annotations

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]


def _ignore_lines() -> list[str]:
    return [line.strip() for line in (REPO_ROOT / ".dockerignore").read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.startswith("#")]


def test_the_image_context_leaves_out_tests_and_the_eval_harnesses():
    lines = _ignore_lines()
    dockerfile = (REPO_ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert "COPY backend/ /app/backend/" in dockerfile
    assert "COPY --from=core-source /app/backend/ ./" in dockerfile
    assert lines[0] == "*" and "backend/tests/" in lines
    assert lines.index("backend/tests/") > lines.index("!backend/**"), "a later line wins over the whitelist"
    assert not [line for line in lines if line.startswith("!") and line[1:].startswith(("tools", "backend/tests"))]


def test_local_build_output_cannot_overlay_the_packaged_web_client():
    lines = _ignore_lines()
    for directory in ("backend/app/web/static/chat/", "backend/build/"):
        assert lines.index(directory) > lines.index("!backend/**")
