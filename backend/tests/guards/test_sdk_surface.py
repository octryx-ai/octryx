"""The host uses only the documented surface of each SDK, so an SDK can change its internals on its own."""

import importlib
import tomllib
from pathlib import Path

import pytest

from tests.guards._sdk_boundaries import local_sdks
from tests.guards._sdk_surface import sdk_surface, unsupported_imports

BACKEND = Path(__file__).resolve().parents[2]
PACKAGES = local_sdks(BACKEND)
ROOTS = {
    tomllib.loads((package / "pyproject.toml").read_text())["project"]["name"].replace("-", "_")
    for package in PACKAGES
}
EXAMPLE = {"octryx_example": {"run"}, "octryx_example.rules": {"Rule"}}


def test_every_sdk_documents_its_root_and_exports_what_it_documents():
    surface = sdk_surface(PACKAGES)
    assert not ROOTS - surface.keys()
    assert not [module for module, names in surface.items() if not names]
    missing = [f"{module}.{name}" for module, names in surface.items() for name in names or ()
               if not hasattr(importlib.import_module(module), name)]
    assert missing == []


def test_the_host_imports_only_the_documented_surface():
    surface = sdk_surface(PACKAGES)
    problems = []
    for path in sorted((BACKEND / "app").rglob("*.py")):
        source = path.read_text(encoding="utf-8")
        if any(root in source for root in ROOTS):
            problems += [f"{path.relative_to(BACKEND)}:{item}" for item in unsupported_imports(source, ROOTS, surface)]
    assert problems == []


@pytest.mark.parametrize("source", [
    "from octryx_example import helper",
    "from octryx_example import internal",
    "from octryx_example.internal import run",
    "from octryx_example.rules import parse",
    "def late():\n    import octryx_example.internal",
])
def test_an_undocumented_import_is_reported(source):
    assert unsupported_imports(source, {"octryx_example"}, EXAMPLE)


@pytest.mark.parametrize("source", [
    "import octryx_example",
    "import octryx_example.rules as rules",
    "from octryx_example import rules, run",
    "from octryx_example.rules import Rule",
    "from other import internal",
])
def test_a_documented_import_is_accepted(source):
    assert not unsupported_imports(source, {"octryx_example"}, EXAMPLE)
