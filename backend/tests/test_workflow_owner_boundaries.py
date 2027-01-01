"""Work Plans and workflow runs reach other packages only through those packages' public names."""

from __future__ import annotations

import pytest

from tests.guards._import_cycles import package_of
from tests.guards._import_graph import app_sources, index_sources
from tests.guards._private_imports import private_references


@pytest.mark.parametrize("package", ["app.services.secure_work", "app.services.workflow_runs"])
def test_the_package_uses_no_private_name_of_another(package):
    index = index_sources(app_sources())
    modules = [module for module in index.app_modules if package_of(module) == package]
    assert len(modules) > 100
    assert {item for module in modules for item in private_references(index, module)} == set()
