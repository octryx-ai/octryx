"""Exercise the real shell entry point in a throwaway checkout with recording executables."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def checkout(root: Path) -> Path:
    entry = root / "scripts/full-regression.sh"
    entry.parent.mkdir()
    shutil.copy(ROOT / "scripts/full-regression.sh", entry)
    recorder = root / "record"
    recorder.write_text("""#!/bin/sh
set -e
echo "$PWD $0 $*" >> "$LOG"
if [ "$*" = "-m alembic heads" ]; then echo "$HEADS"; fi
if [ "$*" = "$FAIL" ]; then exit 17; fi
case "$0:$1" in
    */uv:venv) mkdir -p "$5/bin" && ln -s "$0" "$5/bin/python" ;;
    */uv:pip)
        case "$*" in
            *"/dist/"*.whl*) ln -s "$4" "$(dirname "$4")/octryx-impact" && ln -s "$4" "$(dirname "$4")/octryx-connector" ;;
        esac ;;
esac
""")
    recorder.chmod(0o755)
    for tool in ("bin/git", "bin/gitleaks", "bin/uv", "bin/helm", "bin/npm",
                 "backend/.venv/bin/python", "clients/octryx-claude/.venv/bin/python",
                 "frontend/chat/node_modules/.bin/tsc"):
        binary = root / tool
        binary.parent.mkdir(parents=True, exist_ok=True)
        binary.symlink_to(recorder)
    return entry


def invoke(entry: Path, *args: str, fail: str = "?") -> subprocess.CompletedProcess:
    root = entry.parents[1]
    env = dict(os.environ, PATH=f"{root}/bin:/usr/bin:/bin", LOG=str(root / "log"), FAIL=fail)
    env.setdefault("HEADS", "abc (head)")
    return subprocess.run([entry, *args], cwd=root.parent, env=env, capture_output=True, text=True)


def test_gate_includes_each_suite(tmp_path):
    result = invoke(checkout(tmp_path), "--mode", "pr")
    assert result.returncode == 0, result.stderr
    log = (tmp_path / "log").read_text()
    for expected in ("uv lock --check", "gitleaks", "uv build --wheel", "check_launcher_package.py",
                     "sdk/bin/python -I -c import octryx_claude", "sdk/bin/octryx-impact --help",
                     "source/backend/review-sdk/tests", "uv export --locked --only-group review-tests",
                     "runners.splitNonRoot=true", "runners.splitNonRoot=false", "ruff check", "pytest", "octryx-claude .venv/bin/python",
                     "tests.guards.module_boundaries", "npm test", "npm run lint", "tsc --noEmit", "npm run build", "helm lint"):
        assert expected in log


@pytest.mark.parametrize("case", ["missing", "failed", "sdk", "invalid"])
def test_partial_success_is_not_a_pass(tmp_path, case):
    entry = checkout(tmp_path)
    if case == "missing":
        (tmp_path / "frontend/chat/node_modules/.bin/tsc").unlink()
    failure = {"failed": "test", "sdk": "--help"}.get(case, "?")
    result = invoke(entry, "--mode", "invalid" if case == "invalid" else "pr", fail=failure)
    assert result.returncode != 0
    if case in {"failed", "sdk"}:
        assert result.returncode == 17


def test_pull_request_scans_committed_changes(tmp_path, monkeypatch):
    monkeypatch.setenv("OCTRYX_BASE_SHA", "abc123")
    assert invoke(checkout(tmp_path), "--mode", "pr").returncode == 0
    log = (tmp_path / "log").read_text()
    assert "git diff --check abc123...HEAD" in log
    assert "gitleaks git " in log and "--log-opts=abc123..HEAD" in log


@pytest.mark.parametrize("heads", ["", "aaa (head)\nbbb (head)"])
def test_requires_one_migration_head(tmp_path, monkeypatch, heads):
    monkeypatch.setenv("HEADS", heads)
    assert invoke(checkout(tmp_path), "--mode", "pr").returncode != 0
