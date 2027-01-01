"""The selection and platform agent contracts stay below every package cycle and own what they publish."""

from __future__ import annotations

import ast
import importlib

import pytest

from app.services.platform_agent_contracts import identity
from tests.guards._import_cycles import cycles, import_edges, package_of
from tests.guards._import_graph import app_sources, index_sources

LEAVES: dict[str, frozenset[str]] = {
    "app.services.platform_agent_contracts": frozenset(),
    "app.services.workflow_selection": frozenset({"app.services.project_activity"}),
}
REMOVED_EDGES: tuple[tuple[str, str], ...] = (
    ("app.services.run_admission", "app.services.platform_agents"),
    ("app.schemas", "app.services.workflow_contracts"),
    ("app.services.workflow_contracts", "app.services.workflow_routing"),
)
CONTRACTS: tuple[str, ...] = (
    "app.services.platform_agent_contracts.ceilings",
    "app.services.platform_agent_contracts.identity",
    "app.services.workflow_selection.decisions",
    "app.services.workflow_selection.policy_intent",
    "app.services.workflow_selection.resolution_states",
    "app.services.workflow_selection.selection",
)
# The routing modules keep the names they always had; the contract owns the shared ones.
SHARED_STATES: tuple[tuple[str, frozenset[str]], ...] = (
    ("explicit_selection", frozenset({
        "EXPLICIT_WORKFLOW_SELECTION_SOURCE", "EXPLICIT_WORKFLOW_SELECTION_STATUS_UNKNOWN_KEY"})),
    ("platform_selection", frozenset({"PLATFORM_WORKFLOW_SELECTION_SOURCE", "PLATFORM_WORKFLOW_SELECTION_STATUS"})),
    ("proposal_states", frozenset({
        "STATUS_DISABLED", "STATUS_NEEDS_CONFIRMATION", "WORKFLOW_PROPOSAL_KEY", "WORKFLOW_PROPOSAL_SOURCE"})),
)


def _defined_names(module: str) -> set[str]:
    tree = ast.parse(app_sources()[f"{module.replace('.', '/')}.py"])
    names = {node.name for node in tree.body if isinstance(node, ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef)}
    for node in tree.body:
        targets = node.targets if isinstance(node, ast.Assign) else [node.target] if isinstance(
            node, ast.AnnAssign) else []
        names.update(target.id for target in targets if isinstance(target, ast.Name))
    return names - {"__all__"}


@pytest.fixture(scope="module")
def graph() -> dict[str, set[str]]:
    index = index_sources(app_sources())
    found: dict[str, set[str]] = {}
    for module in index.app_modules:
        origin = package_of(module)
        targets = {package_of(edge) for edge in import_edges(index, module, module_level_only=False)}
        found.setdefault(origin, set()).update(targets - {origin})
    return found


@pytest.mark.parametrize("leaf", sorted(LEAVES))
def test_a_contract_leaf_imports_only_its_lower_packages(graph, leaf):
    assert graph[leaf] - {"app", "app.services"} <= LEAVES[leaf]


def test_no_leaf_and_no_workflow_contract_is_in_a_package_cycle(graph):
    members = {name for component in cycles(graph) for name in component}
    assert members.isdisjoint({*LEAVES, "app.services.workflow_contracts"})


@pytest.mark.parametrize(("origin", "target"), REMOVED_EDGES)
def test_the_back_edge_is_gone(graph, origin, target):
    assert target not in graph[origin]


def test_every_contract_module_is_listed():
    modules = {path.removesuffix(".py").replace("/", ".") for path in app_sources() if not path.endswith("__init__.py")}
    assert set(CONTRACTS) == {module for module in modules if package_of(module) in LEAVES}


@pytest.mark.parametrize("contract", CONTRACTS)
def test_a_contract_defines_every_name_it_publishes(contract):
    public = set(importlib.import_module(contract).__all__)
    assert public and public <= _defined_names(contract)


def test_the_stored_selection_states_keep_their_values():
    states = importlib.import_module("app.services.workflow_selection.resolution_states")
    assert {name: getattr(states, name) for name in states.__all__} == {
        "EXPLICIT_WORKFLOW_SELECTION_SOURCE": "explicit_workflow_key",
        "EXPLICIT_WORKFLOW_SELECTION_STATUS_UNKNOWN_KEY": "unknown_key",
        "PLATFORM_WORKFLOW_SELECTION_SOURCE": "platform_service",
        "PLATFORM_WORKFLOW_SELECTION_STATUS": "selected",
        "STATUS_DISABLED": "disabled",
        "STATUS_NEEDS_CONFIRMATION": "needs_confirmation",
        "WORKFLOW_PROPOSAL_KEY": "workflow_proposal",
        "WORKFLOW_PROPOSAL_SOURCE": "workflow_proposal",
    }


def test_a_platform_agent_never_reports_an_agent_mode():
    assert identity.PLATFORM_AGENT_KEYS == ("assistant", "engineer", "reviewer")
    assert identity.agent_mode_of({"builtinKey": "engineer", "agentType": "coding"}) == ""
    assert identity.agent_mode_of({"builtinKey": "custom", "agentType": "coding"}) == "coding"
    assert identity.agent_mode_of({"agent_type": "general"}) == "general"
    assert identity.agent_mode_of(None) == "" and not identity.is_platform_agent_key(None)


@pytest.mark.parametrize(("module", "shared"), SHARED_STATES)
def test_routing_hands_out_the_shared_states_without_a_second_definition(module, shared):
    owner = "app.services.workflow_selection.resolution_states"
    old = f"app.services.workflow_routing.{module}"
    before, states = importlib.import_module(old), importlib.import_module(owner)
    # Equal strings are often one object in Python, so the definitions themselves are compared too.
    assert shared <= _defined_names(owner)
    assert shared.isdisjoint(_defined_names(old))
    assert shared <= set(before.__all__)
    assert {name: getattr(before, name) for name in shared} == {name: getattr(states, name) for name in shared}
