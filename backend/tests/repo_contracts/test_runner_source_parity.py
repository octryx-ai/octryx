"""The runner image check compares installed launcher sources with the checkout; docker is a recording double."""

from __future__ import annotations

import hashlib
import importlib.util
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
CHECK = "check-runner-image.sh"
HELPER = "runner_source_parity.py"
LIB = "opt/octryx/lib"
CLIENT = "clients/octryx-claude"
SETUP = 'VENDORED = Path("octryx_claude") / "_vendored"\nSCRIPTS = ("helper.py",)\nraise RuntimeError("never run")\n'
PACKAGE_DATA = '[tool.setuptools.package-data]\noctryx_claude = ["*.json"]\n'
# Checkout path -> image path of a minimal runner.
INSTALLED = {
    f"{CLIENT}/octryx_claude/__init__.py": f"{LIB}/octryx_claude/__init__.py",
    f"{CLIENT}/octryx_claude/state.py": f"{LIB}/octryx_claude/state.py",
    f"{CLIENT}/octryx_claude/nested/__init__.py": f"{LIB}/octryx_claude/nested/__init__.py",
    f"{CLIENT}/octryx_claude/os_junk.json": f"{LIB}/octryx_claude/os_junk.json",
    "backend/scripts/helper.py": f"{LIB}/octryx_claude/_vendored/helper.py",
    "docker/runner/split.py": "opt/split/runner.py",
    "docker/runner/entry.sh": "opt/octryx/entry.sh",
}
FAKE_DOCKER = """#!/bin/sh
printf '%s\\n' "$*" >> "$WORK/docker.log"
case "$*" in
    *"-I - inventory /") [ -z "$DOCKER_EXIT" ] || exit "$DOCKER_EXIT"
        exec "$TEST_PYTHON" -I - inventory "$WORK/image" ;;
    *"-I -") cat > "$WORK/runtime.py" ;;
    *) exit 64 ;;
esac
"""


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _executable(path: Path, text: str) -> None:
    _write(path, text)
    path.chmod(0o755)


def _helper():
    spec = importlib.util.spec_from_file_location("runner_source_parity", REPO_ROOT / "scripts" / HELPER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def work(tmp_path: Path) -> Path:
    checkout = tmp_path / "checkout"
    for source, installed in INSTALLED.items():
        _write(checkout / source, f"# {source}\n")
        _write(tmp_path / "image" / installed, f"# {source}\n")
    _write(checkout / CLIENT / "setup.py", SETUP)
    _write(checkout / CLIENT / "pyproject.toml", PACKAGE_DATA)
    (checkout / "scripts").mkdir()
    for name in (CHECK, HELPER):
        shutil.copy(REPO_ROOT / "scripts" / name, checkout / "scripts" / name)
    _executable(tmp_path / "bin/docker", FAKE_DOCKER)
    _executable(tmp_path / "bin/python3", '#!/bin/sh\nexec "$TEST_PYTHON" "$@"\n')
    return tmp_path


def _check(work: Path, *args: str, docker_exit: str = "") -> subprocess.CompletedProcess:
    env = dict(os.environ, PATH=f"{work}/bin:/usr/bin:/bin", WORK=str(work), TEST_PYTHON=sys.executable,
               DOCKER_EXIT=docker_exit)
    return subprocess.run(["bash", str(work / "checkout/scripts" / CHECK), *args], cwd=work, env=env,
                          capture_output=True, text=True, timeout=60)


def test_matching_image_passes_and_keeps_the_isolated_runtime_checks(work: Path) -> None:
    result = _check(work, "runner:test")
    assert result.returncode == 0, result.stderr
    assert result.stdout == f"Runner sources match this checkout ({len(INSTALLED)} files)\n"
    runs = (work / "docker.log").read_text().splitlines()
    assert len(runs) == 2
    for run in runs:
        for option in ("--pull=never", "--read-only", "--network=none", "--cap-drop=ALL", "--user=10001:10002"):
            assert option in run
        assert "--volume" not in run and "--mount" not in run and " -v " not in run
    program = (work / "runtime.py").read_text()
    for kept in ("runner.agent_command()", "octryx-impact", "claude_agent_sdk", "transcript_secrets"):
        assert kept in program


@pytest.mark.parametrize("installed", INSTALLED.values())
@pytest.mark.parametrize("change", ["missing", "modified"])
def test_every_installed_source_is_compared(work: Path, installed: str, change: str) -> None:
    path = work / "image" / installed
    if change == "missing":
        path.unlink()
    else:
        path.write_text("# other\n")
    result = _check(work, "runner:test")
    assert result.returncode == 1
    assert f"{change}: /{installed}" in result.stderr
    assert not (work / "runtime.py").exists()


@pytest.mark.parametrize("extra", ["octryx_claude/removed.py", "octryx_claude/_vendored/extra.py",
                                   "octryx_claude/legacy.pyc", "octryx_claude/native.so", "json.py",
                                   "octryx_claude/extra.json", "octryx_claude/nested/extra.json"])
def test_unexpected_importable_or_data_files_fail(work: Path, extra: str) -> None:
    _write(work / "image" / LIB / extra, "")
    result = _check(work, "runner:test")
    assert result.returncode == 1
    assert f"unexpected: /{LIB}/{extra}" in result.stderr


def test_a_linked_package_directory_is_unexpected(work: Path) -> None:
    (work / "elsewhere").mkdir()
    (work / "image" / LIB / "octryx_claude/linked").symlink_to(work / "elsewhere", target_is_directory=True)
    assert f"unexpected: /{LIB}/octryx_claude/linked" in _check(work, "runner:test").stderr


def test_every_difference_is_reported_once_in_path_order(work: Path) -> None:
    package = work / "image" / LIB / "octryx_claude"
    _write(package / "extra.json", "{}")
    _write(package / "os_junk.json", "{}")
    (package / "state.py").unlink()
    result = _check(work, "runner:test")
    assert result.returncode == 1
    assert result.stdout == ""
    assert result.stderr == (
        "Runner source parity failed: the image differs from this checkout:\n"
        f"  unexpected: /{LIB}/octryx_claude/extra.json\n"
        f"  modified: /{LIB}/octryx_claude/os_junk.json\n"
        f"  missing: /{LIB}/octryx_claude/state.py\n"
    )


def test_installer_output_and_stale_local_copies_are_ignored(work: Path) -> None:
    for generated in ("octryx_claude/__pycache__/state.cpython-312.pyc", "octryx_claude-1.dist-info/METADATA",
                      "octryx_claude-1.dist-info/direct_url.json", "bin/octryx"):
        _write(work / "image" / LIB / generated, "generated")
    _write(work / "checkout" / CLIENT / "octryx_claude/_vendored/helper.py", "# stale local build\n")
    result = _check(work, "runner:test")
    assert result.returncode == 0, result.stderr


def test_checkout_caches_are_ignored(work: Path) -> None:
    client = work / "checkout" / CLIENT
    _write(client / "pyproject.toml", PACKAGE_DATA.replace("*.json", "**/*.json"))
    for cached in ("__pycache__/state.cpython-312.pyc", "__pycache__/cache.json", "nested/__pycache__/cache.json",
                   "legacy.pyc"):
        _write(client / "octryx_claude" / cached, "cached")
    result = _check(work, "runner:test")
    assert result.returncode == 0, result.stderr
    assert result.stdout == f"Runner sources match this checkout ({len(INSTALLED)} files)\n"


def test_data_declared_for_a_subpackage_is_expected(work: Path) -> None:
    client = work / "checkout" / CLIENT
    _write(client / "pyproject.toml", PACKAGE_DATA + '"octryx_claude.nested" = ["rules.json"]\n')
    _write(client / "octryx_claude/nested/rules.json", "{}")
    assert f"missing: /{LIB}/octryx_claude/nested/rules.json" in _check(work, "runner:test").stderr


def test_a_container_failure_fails_the_check(work: Path) -> None:
    result = _check(work, "runner:test", docker_exit="125")
    assert result.returncode == 125
    assert not (work / "runtime.py").exists()


def test_the_image_argument_stays_required(work: Path) -> None:
    result = _check(work)
    assert result.returncode != 0
    assert "Usage: scripts/check-runner-image.sh LOCAL_IMAGE" in result.stderr
    assert not (work / "docker.log").exists()


@pytest.mark.parametrize("report", ["", "not json", "[]"])
def test_an_invalid_inventory_is_rejected(work: Path, report: str) -> None:
    helper = _helper()
    with pytest.raises(helper.ParityError, match="no valid source inventory"):
        helper.compare(work / "checkout", report)


def test_packaging_that_cannot_be_read_is_rejected(work: Path) -> None:
    helper = _helper()
    _write(work / "checkout" / CLIENT / "setup.py", "SCRIPTS = tuple(find_scripts())\n")
    with pytest.raises(helper.ParityError, match="must stay literal"):
        helper.checkout_inventory(work / "checkout")


@pytest.mark.parametrize("project", [
    "", "not toml", PACKAGE_DATA.replace("octryx_claude", '"*"'), PACKAGE_DATA.replace("*.json", "*.txt"),
    PACKAGE_DATA.replace('["*.json"]', '"*.json"'),
])
def test_package_data_that_cannot_be_checked_is_rejected(work: Path, project: str) -> None:
    helper = _helper()
    _write(work / "checkout" / CLIENT / "pyproject.toml", project)
    with pytest.raises(helper.ParityError, match="package-data must list"):
        helper.checkout_inventory(work / "checkout")


def test_the_real_packaging_is_understood() -> None:
    expected = _helper().checkout_inventory(REPO_ROOT)
    source = REPO_ROOT / "backend/scripts/transcript_secrets.py"
    installed = f"{LIB}/octryx_claude/_platform_scripts/transcript_secrets.py"
    assert expected[installed] == hashlib.sha256(source.read_bytes()).hexdigest()
    data = REPO_ROOT / CLIENT / "octryx_claude/os_junk.json"
    assert expected[f"{LIB}/octryx_claude/os_junk.json"] == hashlib.sha256(data.read_bytes()).hexdigest()
    assert {f"{LIB}/octryx_claude/runner.py","opt/split/runner.py", "opt/octryx/entry.sh"} <= expected.keys()
