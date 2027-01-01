"""The committed catalog is what its generator writes from the tool definitions, in their order."""

from __future__ import annotations

import subprocess
import sys
from importlib.util import module_from_spec, spec_from_file_location
from itertools import chain
from pathlib import Path
from types import ModuleType

import pytest

from app.tool_contracts.catalog import BUILT_IN_TOOL_NAMES, TOOL_NAMES_BY_DOMAIN
from app.tool_definitions import get_all_definitions
from app.tool_definitions.getters import DEFINITION_GETTERS

_BACKEND = Path(__file__).resolve().parents[3]
_SCRIPT = _BACKEND / "scripts" / "generate_tool_catalog.py"


@pytest.fixture(scope="module")
def generator() -> ModuleType:
    spec = spec_from_file_location("generate_tool_catalog", _SCRIPT)
    assert spec and spec.loader
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_committed_catalog_is_current() -> None:
    done = subprocess.run([sys.executable, str(_SCRIPT), "--check"], cwd=_BACKEND, capture_output=True, text=True)
    assert done.returncode == 0, done.stdout + done.stderr


def test_the_catalog_keeps_the_domain_and_tool_order_of_the_definitions() -> None:
    assert list(TOOL_NAMES_BY_DOMAIN) == list(dict.fromkeys(g.__module__.rpartition(".")[2] for g in DEFINITION_GETTERS))
    assert list(chain.from_iterable(TOOL_NAMES_BY_DOMAIN.values())) == list(get_all_definitions())
    assert frozenset(get_all_definitions()) == BUILT_IN_TOOL_NAMES


def test_rendering_is_reproducible_and_loads_back_in_order(generator: ModuleType) -> None:
    names = {"long": tuple(f"tool_with_a_rather_long_name_{n}" for n in (9, 1, 5, 3, 7)), "one": ("z",), "none": ()}
    text = generator.render(names)
    assert text == generator.render(names)
    assert max(map(len, text.splitlines())) <= 120
    loaded: dict = {}
    exec(compile(text, "catalog.py", "exec"), loaded)  # noqa: S102 - the generator's own output
    assert list(loaded["TOOL_NAMES_BY_DOMAIN"].items()) == list(names.items())
    assert loaded["BUILT_IN_TOOL_NAMES"] == {*names["long"], "z"}


def test_a_name_defined_twice_is_refused(generator: ModuleType) -> None:
    with pytest.raises(ValueError, match="Duplicate tool definition: same"):
        generator.names_by_domain((lambda: {"same": {}}, lambda: {"same": {}}))
