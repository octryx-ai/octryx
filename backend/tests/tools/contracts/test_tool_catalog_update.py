"""Exercise the real catalog generator against new definitions and missing or outdated catalogs."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

_BACKEND = Path(__file__).resolve().parents[3]
_COMMAND = "backend/scripts/generate_tool_catalog.py"
_CATALOG = "app/tool_contracts/core_catalog.py"

_NEW_DOMAIN = '''"""A new domain."""


def get_probe_domain_definitions() -> dict[str, dict]:
    return {name: {"type": "function", "function": {"name": name, "description": "Probe.", "parameters": {
        "type": "object", "properties": {}}}} for name in ("probe_zeta", "probe_alpha")}
'''
_NEW_TOOL_IN_SKILLS = '''

_skills_before = get_skills_definitions


def get_skills_definitions() -> dict[str, dict]:
    return {**_skills_before(), "skill_probe": {"type": "function", "function": {
        "name": "skill_probe", "description": "Probe.", "parameters": {"type": "object", "properties": {}}}}}
'''
_NEW_GETTER = '''
from .probe_domain import get_probe_domain_definitions

DEFINITION_GETTERS = (*DEFINITION_GETTERS, get_probe_domain_definitions)
'''
_REPORT = '''
import json
from app.tool_contracts.catalog import TOOL_NAMES_BY_DOMAIN
from app.tool_definitions import get_all_definitions, get_tool_definition_metadata
print(json.dumps({"domains": list(TOOL_NAMES_BY_DOMAIN), "skills": TOOL_NAMES_BY_DOMAIN["skills"],
                  "probe": TOOL_NAMES_BY_DOMAIN["probe_domain"], "defined": list(get_all_definitions())[-2:],
                  "owners": [get_tool_definition_metadata(n).owner_type for n in ("skill_probe", "probe_zeta")]}))
'''


def _link_children(source: Path, target: Path, *, copied: set[str]) -> None:
    target.mkdir(parents=True)
    for child in source.iterdir():
        if child.name in copied:
            shutil.copytree(child, target / child.name, ignore=shutil.ignore_patterns("__pycache__"))
        elif child.name != "__pycache__":
            (target / child.name).symlink_to(child)


def _run(backend: Path, *arguments: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, *arguments], cwd=backend, capture_output=True, text=True,
                          env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})


@pytest.fixture
def backend(tmp_path: Path) -> Path:
    root = tmp_path / "backend"
    _link_children(_BACKEND / "app", root / "app", copied={"connector_packs", "tool_contracts", "tools", "tool_definitions"})
    (root / "scripts").mkdir()
    shutil.copy(_BACKEND / "scripts" / "generate_tool_catalog.py", root / "scripts")
    return root


def _add_tools(backend: Path) -> None:
    definitions = backend / "app/tool_definitions"
    assert not definitions.is_symlink()
    (definitions / "probe_domain.py").write_text(_NEW_DOMAIN, encoding="utf-8")
    for name, addition in (("skills.py", _NEW_TOOL_IN_SKILLS), ("getters.py", _NEW_GETTER)):
        path = definitions / name
        path.write_text(path.read_text(encoding="utf-8") + addition, encoding="utf-8")


def test_new_tools_are_refused_with_the_command_that_adds_them(backend: Path) -> None:
    _add_tools(backend)
    before = (backend / _CATALOG).read_bytes()
    checked = _run(backend, "scripts/generate_tool_catalog.py", "--check")
    assert checked.returncode == 1
    assert "skill_probe" in checked.stderr and "probe_zeta" in checked.stderr and _COMMAND in checked.stderr
    assert (backend / _CATALOG).read_bytes() == before
    used = _run(backend, "-c", "from app.tool_definitions import get_all_definitions; get_all_definitions()")
    assert "not in the contract catalog: skill_probe" in used.stderr and _COMMAND in used.stderr


@pytest.mark.parametrize("old", [
    pytest.param(None, id="missing"),
    pytest.param("def broken(:\n<<<<<<< conflict", id="syntax-error"),
    pytest.param("", id="empty"),
    pytest.param('TOOL_NAMES_BY_DOMAIN = {"gone": ("x",)}\nBUILT_IN_TOOL_NAMES = frozenset({"x"})\n', id="stale"),
    pytest.param("committed", id="committed"),
])
def test_one_command_adds_new_tools_whatever_the_old_catalog_is(backend: Path, old: str | None) -> None:
    _add_tools(backend)
    catalog = backend / _CATALOG
    if old is None:
        catalog.unlink()
    elif old != "committed":
        catalog.write_text(old, encoding="utf-8")

    updated = _run(backend, "scripts/generate_tool_catalog.py")
    assert updated.returncode == 0, updated.stderr
    assert _run(backend, "scripts/generate_tool_catalog.py", "--check").returncode == 0

    done = _run(backend, "-c", _REPORT)
    assert done.returncode == 0, done.stderr
    report = json.loads(done.stdout)
    assert report["domains"][-1] == "probe_domain"
    assert report["skills"][-1] == "skill_probe"
    assert report["probe"] == report["defined"] == ["probe_zeta", "probe_alpha"]
    assert report["owners"] == ["built_in", "built_in"]
