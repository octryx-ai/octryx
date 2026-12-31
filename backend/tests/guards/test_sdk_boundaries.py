"""An SDK must work without the host or a sibling checkout, including imports inside functions."""

from pathlib import Path

import pytest

from tests.guards._sdk_boundaries import check_sdk, local_sdks

BACKEND = Path(__file__).resolve().parents[2]


def test_all_local_sdks_have_a_host_dependency_and_an_isolated_import_graph():
    packages = local_sdks(BACKEND)
    assert packages == set(BACKEND.glob("*-sdk"))
    assert packages
    assert not [problem for package in sorted(packages) for problem in check_sdk(package)]


@pytest.mark.parametrize("source", [
    "def run():\n    import app.services\n",
    "from octryx_other import engine",
    "from importlib import import_module as load\nload('app.config')",
    "import importlib as lib\nlib.import_module('app.services')",
    "from .. import host",
    "__import__('app')",
    "import importlib\nimportlib.import_module(name='app.services')",
    "from importlib import import_module as load\nload(name='app.config')",
    "import importlib\nload = importlib.import_module\nload(name='app.config')",
    "import importlib\nimportlib.import_module('.config', package='app')",
    "import builtins\nbuiltins.__import__(name='app')",
    "__import__('host', globals(), level=2)",
    "import third_party",
])
def test_a_host_or_undeclared_dependency_is_reported(tmp_path, source):
    sdk = tmp_path / "example-sdk"
    package = sdk / "src" / "octryx_example"
    package.mkdir(parents=True)
    (sdk / "pyproject.toml").write_text('[project]\nname="octryx-example"\ndependencies=[]\n')
    (package / "__init__.py").write_text("import json\nfrom . import helpers\n")
    module = package / "helpers.py"
    module.write_text("from typing import Any\n")
    assert not check_sdk(sdk)
    module.write_text(source)
    assert any("helpers.py" in error for error in check_sdk(sdk))
