"""The session package leaves its removed edges removed, and the contracts that replaced them never lead back to it."""

from __future__ import annotations

from collections import deque

import pytest

from tests.guards._import_graph import app_sources, index_sources
from tests.guards.module_boundaries import python_edges

SESSION = "app.services.session"
REMOVED = (
    "app.services.agent_board",
    "app.services.agent_gateway",
    "app.services.attention",
    "app.services.knowledge",
    "app.services.product_run",
    "app.services.secure_work",
)
CONTRACTS = (
    "app.services.product_run_contracts",
    "app.services.session_contracts",
    "app.services.turn_execution_contract",
    "app.services.workflow_contracts",
)


@pytest.fixture(scope="module")
def graph() -> dict[str, set[str]]:
    found, _private = python_edges(index_sources(app_sources()))
    return found


def reachable(graph: dict[str, set[str]], start: str) -> set[str]:
    seen, waiting = {start}, deque([start])
    while waiting:
        for target in graph.get(waiting.popleft(), ()):
            if target not in seen:
                seen.add(target)
                waiting.append(target)
    return seen


@pytest.mark.parametrize("target", REMOVED)
def test_the_session_package_does_not_import(graph, target):
    assert target not in graph[SESSION]


@pytest.mark.parametrize("package", CONTRACTS)
def test_a_contract_the_session_uses_never_leads_back_to_it(graph, package):
    assert SESSION not in reachable(graph, package)


def test_the_tool_decision_does_not_call_the_session_back(graph):
    assert SESSION not in graph["app.services.agent_gateway"]
