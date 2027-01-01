"""Services read shared contracts from their owner: the edges removed for that stay removed, and each contract module
stays outside every import cycle."""

from __future__ import annotations

import pytest

from tests.guards._import_cycles import cycles
from tests.guards._import_graph import app_sources, index_sources
from tests.guards.module_boundaries import python_edges

SERVICES = "app.services."


@pytest.fixture(scope="module")
def graph():
    return python_edges(index_sources(app_sources()))[0]


@pytest.mark.parametrize(("source", "target"), [
    ("code_intelligence", "app.tools"),
    ("document_ingestion", "app.tools"),
    ("git_credentials", "app.tools"),
    ("knowledge_chunking", "app.services.knowledge_graph"),
    ("knowledge_graph", "app.services.knowledge_chunking"),
    ("problems", "app.services.flows"),
    ("product_run", "app.services.knowledge"),
    ("product_run", "app.services.session"),
    ("project", "app.services.knowledge"),
    ("project_resource_policy", "app.services.workflow_routing"),
    ("servicenow_record_query", "app.services.knowledge"),
])
def test_a_removed_edge_stays_removed(graph, source, target):
    assert SERVICES + source in graph, "the package was renamed: name it here again"
    assert target not in graph[SERVICES + source]


def test_the_shared_contracts_are_in_no_import_cycle(graph):
    owners = {SERVICES + name for name in (
        "agent_session_knowledge", "execution_gate_contract", "external_shadow_session", "git_credentials",
        "html_markdown", "knowledge_contracts", "knowledge_search_ranking", "registered_repositories",
        "repository_hosts", "repository_identity", "servicenow_record_query",
    )}
    assert owners <= set(graph)
    assert owners & {package for cycle in cycles(graph) for package in cycle} == set()
