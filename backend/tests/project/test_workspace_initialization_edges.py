"""Creating a Workspace never leads from ``services.project`` back into the lifecycle service or the Models page."""

from __future__ import annotations

import pytest

from tests.guards._import_cycles import cycles, import_time_cycles
from tests.guards._import_graph import app_sources, index_sources
from tests.guards.module_boundaries import python_edges

PROJECT = "app.services.project"
LIFECYCLE = "app.services.project_lifecycle_service"
MODELS = "app.services.workspace_models"


@pytest.fixture(scope="module")
def index():
    return index_sources(app_sources())


@pytest.fixture(scope="module")
def graph(index):
    return python_edges(index)[0]


def test_the_project_package_imports_neither_the_lifecycle_service_nor_the_models_store(graph):
    assert not {LIFECYCLE, MODELS} & graph[PROJECT]
    assert PROJECT in graph[LIFECYCLE]


def test_the_lifecycle_service_and_the_models_store_are_in_no_package_cycle(graph):
    assert not {LIFECYCLE, MODELS} & {member for component in cycles(graph) for member in component}


def test_the_project_package_adds_no_cycle_edge_and_no_load_cycle(index, graph):
    assert PROJECT in graph
    assert not [found for found in cycles(graph) if PROJECT in found]
    assert not [cycle for cycle in import_time_cycles(index) if any(m.startswith((PROJECT, MODELS)) for m in cycle)]
