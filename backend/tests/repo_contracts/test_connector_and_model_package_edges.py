"""The connector, model catalog and work role packages stay free of their removed package edges."""

from __future__ import annotations

import pytest

from tests.guards._import_graph import app_sources, index_sources
from tests.guards.module_boundaries import graph_debt, python_edges

REMOVED = (
    ("app.services.model_catalog", "app.services.admin"),
    ("app.services.model_catalog", "app.services.data_classification"),
    ("app.services.model_catalog", "app.services.knowledge"),
    ("app.services.model_catalog", "app.services.model_selection"),
    ("app.services.named_connections", "app.services.knowledge"),
    ("app.services.named_connections", "app.services.project"),
    ("app.services.named_connections", "app.services.work_role_model"),
    ("app.services.named_connections", "app.tools"),
    ("app.services.tool_config", "app.services.named_connections"),
    ("app.services.tool_config", "app.tools"),
    ("app.services.work_role_model", "app.services.named_connections"),
    ("app.services.work_role_model", "app.tools"),
)
# The modules that took over the shared parts: none may join a cycle, or the edge only moved.
NEUTRAL = (
    "app.services.connection_availability",
    "app.services.kubernetes_tls",
    "app.services.model_cost",
    "app.services.named_connections",
    "app.services.tool_config",
    "app.services.workspace_connector_config",
    "app.tool_contracts",
)


@pytest.fixture(scope="module")
def graph() -> dict[str, set[str]]:
    return python_edges(index_sources(app_sources()))[0]


@pytest.mark.parametrize(("source", "target"), REMOVED)
def test_a_removed_edge_stays_removed(graph, source, target):
    assert graph[source] and target in graph
    assert target not in graph[source]


def test_the_shared_parts_are_in_no_package_cycle(graph):
    cyclic = {name for item in graph_debt(graph) for name in item.removeprefix("cycle ").split(" -> ")}
    assert set(NEUTRAL) <= set(graph)
    assert cyclic & set(NEUTRAL) == set()
