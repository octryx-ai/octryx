"""The gateway, provider and control-plane packages stay decoupled: the cut edges stay cut, and a package that wires
them together is not reachable from what it wires."""

from __future__ import annotations

from collections import deque

import pytest

from tests.guards._import_graph import app_sources, index_sources
from tests.guards.module_boundaries import python_edges

SERVICES = "app.services."
CUT = (
    ("model_gateway", "control_plane_service"),
    ("model_gateway", "control_plane"),
    ("model_gateway", "policy_engine"),
    ("model_gateway", "knowledge"),
    ("model_gateway", "model_catalog"),
    ("model_gateway", "session"),
    ("model_gateway", "workflow_runs"),
    ("model_gateway", "provider"),
    ("provider", "control_plane"),
    ("control_plane", "model_gateway"),
    ("control_plane", "model_selection"),
)
# Who wires a cut call now, and the owner it calls: the owner must not reach the wiring package again.
WIRED = (
    ("control_plane_service", "model_selection"),
    ("control_plane_service", "model_gateway"),
)


@pytest.fixture(scope="module")
def graph() -> dict[str, set[str]]:
    return python_edges(index_sources(app_sources()))[0]


def way(graph: dict[str, set[str]], start: str, end: str) -> list[str]:
    seen, queue = {start: ""}, deque([start])
    while queue:
        package = queue.popleft()
        if package == end:
            path = [package]
            while seen[path[-1]]:
                path.append(seen[path[-1]])
            return path[::-1]
        for target in sorted(graph.get(package, ())):
            if target not in seen:
                seen[target] = package
                queue.append(target)
    return []


@pytest.mark.parametrize(("source", "target"), CUT)
def test_a_cut_edge_stays_cut(graph, source, target):
    back = way(graph, SERVICES + target, SERVICES + source)
    assert SERVICES + target not in graph[SERVICES + source], f"way back: {' -> '.join(back) or 'none'}"


@pytest.mark.parametrize(("source", "target"), WIRED)
def test_the_wiring_package_is_not_reached_from_what_it_wires(graph, source, target):
    assert way(graph, SERVICES + target, SERVICES + source) == []


def test_the_driver_requires_content_enforcement_without_a_dependency_back(graph):
    # The examination guard pins the measured driver call to enforced_chat on every route.
    driver = "app.agent.providers"
    enforcement = SERVICES + "content_security"
    assert SERVICES + "provider" not in graph[driver]
    assert enforcement in graph[driver]
    assert way(graph, enforcement, driver) == []
