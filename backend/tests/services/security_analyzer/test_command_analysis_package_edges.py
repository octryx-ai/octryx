"""The execution runtime and the command analysis rules stay outside the cycle of packages."""

from functools import cache

import pytest

from tests.guards._import_cycles import import_edges, largest_package_cycle, package_of
from tests.guards._import_graph import ModuleIndex, app_sources, index_sources

RUNTIME = "app.services.execution_runtime"
ANALYSIS = "app.services.command_analysis"


@cache
def _index() -> ModuleIndex:
    return index_sources(app_sources())


def _targets(package: str) -> set[str]:
    index = _index()
    return {package_of(target) for module in index.app_modules if package_of(module) == package
            for target in import_edges(index, module, module_level_only=False)} - {package}


@pytest.mark.parametrize("package", [RUNTIME, ANALYSIS])
def test_the_package_is_outside_the_cycle(package):
    assert package not in largest_package_cycle(_index())


def test_command_analysis_imports_no_other_package_of_the_app():
    assert _targets(ANALYSIS) == set()


def test_the_execution_runtime_imports_neither_the_analyzers_nor_the_platform_settings():
    assert ANALYSIS in _targets(RUNTIME)
    assert _targets(RUNTIME).isdisjoint({"app.services.security_analyzer", "app.services.system_config"})
