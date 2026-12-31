"""Run capability is a lower layer: nothing it reaches imports it back, nor sits in a package cycle itself."""

from __future__ import annotations

import pytest

from tests.guards._import_cycles import cycles, import_edges, package_of
from tests.guards._import_graph import app_sources, index_sources

RUN_CAPABILITY = "app.services.run_capability"
LEAVES = ("app.agent.mode_keys", "app.ai_marker_lines")


@pytest.fixture(scope="module")
def package_graph() -> dict[str, set[str]]:
    index = index_sources(app_sources())
    graph: dict[str, set[str]] = {package_of(module): set() for module in index.app_modules}
    for module in index.app_modules:
        source = package_of(module)
        # Imports inside functions count: a lazy back import is still a dependency.
        targets = {package_of(edge) for edge in import_edges(index, module, module_level_only=False)}
        graph[source] |= targets - {source}
    return graph


def _closure(graph: dict[str, set[str]], package: str) -> set[str]:
    seen: set[str] = set()
    stack = [package]
    while stack:
        for target in graph.get(stack.pop(), set()) - seen:
            seen.add(target)
            stack.append(target)
    return seen


@pytest.mark.parametrize("package", [RUN_CAPABILITY, *LEAVES])
def test_the_layer_depends_on_no_package_of_a_cycle(package_graph, package):
    assert package in package_graph
    cyclic = {member for cycle in cycles(package_graph) for member in cycle}

    assert package not in cyclic
    assert _closure(package_graph, package) & cyclic == set()


@pytest.mark.parametrize("leaf", LEAVES)
def test_a_leaf_contract_reaches_only_the_runtime_defaults(package_graph, leaf):
    assert _closure(package_graph, leaf) <= {"app.agent.runtime_defaults"}
