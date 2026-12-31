"""``app.tool_contracts`` stays below ``app.tools`` and ``app.services``, and the former paths give the same objects."""

from __future__ import annotations

import subprocess
import sys
from importlib import import_module
from pathlib import Path

import pytest

import app.tool_contracts as contracts

_BACKEND = Path(contracts.__file__).resolve().parents[2]
_MODULES = sorted(path.stem for path in Path(contracts.__file__).parent.glob("*.py") if path.stem != "__init__")

_FORMER_PATHS = {
    "app.tools.base": "tool",
    "app.tools.capability_requirements": "capability_requirements",
    "app.tools.context": "context",
    "app.tool_definitions": "metadata",
    "app.tool_definitions.classification": "classification",
    "app.tool_definitions.connector_ownership": "connector_ownership",
    "app.tool_definitions.rest_tool_classes": "rest_tool_classes",
    "app.tool_definitions.surfaces": "surfaces",
    "app.tool_definitions.write_risk": "write_risk",
    "app.tools.results": "results",
    "app.tools.tool_names": "tool_names",
}


def test_loading_every_contract_loads_no_tool_service_or_plugin() -> None:
    script = (
        "import importlib, sys\n"
        f"for name in {_MODULES!r}: importlib.import_module('app.tool_contracts.' + name)\n"
        "loaded = sorted(m for m in sys.modules if m.startswith('app.') and not m.startswith('app.tool_contracts'))\n"
        "print(' '.join(loaded))\n"
    )
    done = subprocess.run([sys.executable, "-c", script], cwd=_BACKEND, capture_output=True, text=True, check=True)
    # The host registry may load only installed manifests and declarative metadata.
    packs = _BACKEND / "app" / "connector_packs"
    allowed = {"app.secret_text", "app.connector_registry", "app.connector_packs"}
    for manifest in packs.glob("*/__init__.py"):
        package = f"app.connector_packs.{manifest.parent.name}"
        allowed.add(package)
        allowed.update(f"{package}.{name}" for name in ("policy", "catalog", "tool_groups"))
    assert set(done.stdout.split()) - allowed == set()


@pytest.mark.parametrize("name", _MODULES)
def test_a_contract_names_no_upper_package_even_inside_a_function(name: str) -> None:
    source = (Path(contracts.__file__).parent / f"{name}.py").read_text(encoding="utf-8")
    imports = [line.split()[1] for line in source.splitlines() if line.strip().startswith("from .")]
    outside = {target for target in imports if target.startswith("..")}
    assert outside <= {"..secret_text"}
    assert "from app." not in source and "import app" not in source and "import_module" not in source


@pytest.mark.parametrize(("former", "contract"), sorted(_FORMER_PATHS.items()))
def test_a_former_path_gives_the_contract_objects(former: str, contract: str) -> None:
    owner = import_module(f"app.tool_contracts.{contract}")
    former_module = import_module(former)
    assert [name for name in owner.__all__ if getattr(former_module, name, None) is not getattr(owner, name)] == []
