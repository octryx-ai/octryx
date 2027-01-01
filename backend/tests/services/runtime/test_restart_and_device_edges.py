"""The restart settlement and the device turns leave their removed package edges removed, without a new cycle."""

from __future__ import annotations

import pytest

from tests.guards._import_graph import app_sources, index_sources
from tests.guards.module_boundaries import BASELINE, graph_debt, python_edges

SERVICES = "app.services."
REMOVED = {
    "runtime_ownership": {"knowledge", "product_run", "session", "workflow_runs"},
    "devices": {"chat_rerun", "mcp_workflow_run_session"},
}
ACYCLIC = {
    "app.after_commit",
    "app.database_time",
    "app.evidence_errors",
    SERVICES + "chat_history",
    SERVICES + "mcp_calling_session",
    SERVICES + "restart_recovery",
}
TOUCHED = ACYCLIC | {SERVICES + name for name in (*REMOVED, "chat_rerun", "mcp_registry_tools", "mcp_governed_dispatch")}


@pytest.fixture(scope="module")
def graph() -> dict[str, set[str]]:
    found, _private = python_edges(index_sources(app_sources()))
    return found


@pytest.mark.parametrize("source", sorted(REMOVED))
def test_the_removed_edges_stay_removed(graph, source):
    assert graph[SERVICES + source] & {SERVICES + target for target in REMOVED[source]} == set()


def test_the_new_owners_are_in_no_cycle_and_nobody_gained_a_cyclic_edge(graph):
    cyclic = [item.removeprefix("cycle ") for item in graph_debt(graph)]
    assert [item for item in cyclic if ACYCLIC & set(item.split(" -> "))] == []
    known = set(BASELINE.read_text().splitlines())
    new = [item for item in cyclic if f"python cycle {item}" not in known]
    assert [item for item in new if TOUCHED & set(item.split(" -> "))] == []


def test_only_the_composition_root_wires_the_restart_settlement(graph):
    users = {source for source, targets in graph.items() if SERVICES + "restart_recovery" in targets}
    assert users == {"app.runtime_setup"}
