"""The content leaf packages stay below every package cycle, and the enforcement serves their vocabulary."""

from __future__ import annotations

import importlib

import pytest

from tests.guards._import_cycles import cycles, import_edges, package_of
from tests.guards._import_graph import app_sources, index_sources

LEAVES: dict[str, frozenset[str]] = {
    "app.services.content_fencing": frozenset({"app.fence_marks", "app.provider_policy"}),
    "app.services.content_contract": frozenset({"app.agent.contracts"}),
    "app.services.content_conversation": frozenset({
        "app.db", "app.models", "app.time_utils", "app.services.content_contract"}),
    "app.services.content_handling": frozenset({"app.db", "app.models", "app.services.content_contract"}),
}
# Enforcement modules with behaviour of their own that also publish the vocabulary of their contract.
SERVED: tuple[tuple[str, str], ...] = (
    ("app.services.content_handling.plan", "app.services.content_contract.handling"),
    ("app.services.content_security.model_call_scope", "app.services.content_contract.model_call_scope"),
    ("app.services.content_routing.decision", "app.services.content_contract.decision_reasons"),
    ("app.services.content_routing.gateway", "app.services.content_contract.gateway_hints"),
    ("app.services.content_routing.gateway_outcome", "app.services.content_contract.gateway_stages"),
    ("app.services.content_routing.conversation_state", "app.services.content_conversation.state"),
)
#: The state's own write takes categories and counts; routing offers ``remember``, which takes a scan report.
NOT_SERVED = frozenset({"remember_findings"})


@pytest.fixture(scope="module")
def edges() -> dict[str, set[str]]:
    index = index_sources(app_sources())
    return {module: import_edges(index, module, module_level_only=False) for module in index.app_modules}


@pytest.fixture(scope="module")
def graph(edges) -> dict[str, set[str]]:
    found: dict[str, set[str]] = {}
    for module, targets in edges.items():
        origin = package_of(module)
        found.setdefault(origin, set()).update({package_of(target) for target in targets} - {origin})
    return found


@pytest.mark.parametrize("leaf", sorted(LEAVES))
def test_a_content_leaf_imports_only_its_lower_packages(graph, leaf):
    assert graph[leaf] <= LEAVES[leaf]


def test_no_content_leaf_is_in_a_package_cycle(graph):
    members = {name for component in cycles(graph) for name in component}
    assert members.isdisjoint(LEAVES)


def test_the_enforcement_reaches_no_runtime_session_or_gateway_owner(edges):
    upper = ("app.agent.runtime", "app.agent.providers", "app.services.session", "app.services.agent_gateway",
             "app.services.model_gateway")
    found = {(module, target) for module, targets in edges.items() for target in targets
             if package_of(module) in ("app.services.content_security", "app.services.content_routing")
             and package_of(target) in upper}
    assert found == set()


def test_routing_decides_without_the_enforcement_that_calls_it(graph):
    assert "app.services.content_security" not in graph["app.services.content_routing"]
    assert "app.services.content_routing" in graph["app.services.content_security"]


@pytest.mark.parametrize(("module", "contract"), SERVED)
def test_an_enforcement_module_serves_the_objects_of_its_contract(module, contract):
    public, owner = importlib.import_module(module), importlib.import_module(contract)
    names = set(owner.__all__) - NOT_SERVED
    assert names and names <= set(public.__all__)
    assert [name for name in sorted(names) if getattr(public, name) is not getattr(owner, name)] == []
