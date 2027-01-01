"""Workflow runs read Action refusals, the emergency hold and session names from their owners, not from their callers."""

from __future__ import annotations

import pytest

from tests.guards._import_cycles import cycles, import_edges, package_of
from tests.guards._import_graph import app_sources, index_sources

RUNS = "app.services.workflow_runs"
OWNERS = ("app.services.action_run_contracts", "app.services.agent_tools_deny", "app.services.ai_marking_tools",
          "app.services.incident_response", "app.services.session_contracts", "app.services.work_claims")


@pytest.fixture(scope="module")
def module_edges() -> dict[str, set[str]]:
    index = index_sources(app_sources())
    return {module: {package_of(edge) for edge in import_edges(index, module, module_level_only=False)}
            for module in index.app_modules}


def test_no_run_module_imports_the_scheduler(module_edges) -> None:
    assert [module for module, targets in module_edges.items()
            if package_of(module) == RUNS and "app.scheduler" in targets] == []


def test_a_deploy_reads_the_hold_from_its_owner(module_edges) -> None:
    targets = module_edges[f"{RUNS}.platform.deploy"]
    assert "app.services.operations" not in targets
    assert "app.services.incident_response" in targets


def test_the_owners_are_in_no_package_cycle(module_edges) -> None:
    graph: dict[str, set[str]] = {}
    for module, targets in module_edges.items():
        graph.setdefault(package_of(module), set()).update(targets - {package_of(module)})
    assert set(OWNERS) <= graph[RUNS]
    assert not {package for cycle in cycles(graph) for package in cycle} & set(OWNERS)
