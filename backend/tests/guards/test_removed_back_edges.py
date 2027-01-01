"""Package back edges that were removed stay removed; only the two packages of an edge are parsed."""

from __future__ import annotations

import pytest

from tests.guards._import_cycles import package_of
from tests.guards._import_graph import app_sources, index_sources
from tests.guards.module_boundaries import python_edges

REMOVED = (
    ("app.services.code_intelligence", "app.tools"),
    ("app.services.model_catalog", "app.services.provider"),
    ("app.services.agent_gateway", "app.services.workspace_settings"),
    ("app.services.coordinator_control", "app.services.session"),
    ("app.services.decisions", "app.services.observability"),
    ("app.services.devices", "app.services.observability"),
    ("app.services.double_text_guard_service", "app.services.session"),
    ("app.services.model_gateway", "app.services.observability"),
    ("app.services.named_connections", "app.services.connector_test"),
    ("app.services.workflow_runs", "app.services.inbound_alerts"),
    ("app.tools", "app.services.admin"),
    ("app.services.attention", "app.services.flow_definitions"),
    ("app.services.workflow_runs", "app.services.flows"),
    ("app.services.workflow_runs", "app.services.flow_definitions"),
    ("app.services.governance", "app.services.approval"),
    ("app.services.ai_marking_responsible", "app.services.pr_review_bot"),
    ("app.services.agent_mode", "app.services.agent_definition_validation"),
    ("app.services.agent_definition_snapshot", "app.services.export_package"),
    ("app.services.skill_catalog", "app.services.plugins"),
    ("app.services.skill_catalog", "app.services.skill_assignment_service"),
    ("app.services.prompt_catalog", "app.services.mcp_knowledge_protocol"),
    ("app.services.work_role_model", "app.services.mcp_knowledge_protocol"),
    ("app.services.workflow_runs", "app.services.mcp_knowledge_protocol"),
    ("app.models", "app.db"),
    ("app.services.admin", "app.services.workflow_runs"),
    ("app.services.knowledge", "app.services.workflow_runs"),
    ("app.services.run_admission", "app.services.workflow_runs"),
    ("app.services.auth", "app.services.admin"),
    ("app.services.problems", "app.services.admin"),
    ("app.services.agent_gateway", "app.tools"),
    ("app.services.mcp_capability_gate", "app.tools"),
    ("app.services.mcp_capability_listing", "app.tools"),
    ("app.db", "app.services.observability"),
    ("app.db", "app.services.data_access"),
    ("app.models", "app.services.flows"),
    ("app.services.model_family_policy", "app.services.policy_lists"),
    ("app.loopback_stub_policy", "app.config"),
    ("app.services.mcp_infra_registration", "app.services.mcp_connector_registration"),
    ("app.web.route_gates", "app.api.routes"),
    ("app.db", "app.mash"),
    ("app.services.project", "app.services.project_lifecycle_service"),
    ("app.services.secret", "app.services.team_notification"),
    ("app.services.tool_access_policy", "app.services.workflow_routing"),
    ("app.services.project", "app.services.workspace_models"),
    ("app.services.named_connections", "app.services.connections"),
    ("app.models", "app.services.content_security"),
    ("app.models", "app.services.secret_masking"),
)


def _module(path: str) -> str:
    return path.removesuffix(".py").removesuffix("/__init__").replace("/", ".")


@pytest.fixture(scope="module")
def sources() -> dict[str, str]:
    return app_sources()


@pytest.mark.parametrize(("source", "target"), REMOVED)
def test_a_removed_back_edge_stays_removed(sources, source, target):
    pair = {path: text for path, text in sources.items() if package_of(_module(path)) in {source, target}}
    assert {package_of(_module(path)) for path in pair} == {source, target}
    graph, _private = python_edges(index_sources(pair))
    assert target not in graph[source]


def test_retired_web_helpers_stay_removed(sources):
    assert not any(path.startswith("app/web/_helpers/") for path in sources)
