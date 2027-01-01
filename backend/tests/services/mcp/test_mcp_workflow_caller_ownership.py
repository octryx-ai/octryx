"""The MCP workflow modules take caller, links and gateway session from their owners, not through Knowledge."""

from __future__ import annotations

import uuid

import pytest

from app.models import Project, Session, User
from app.services import mcp_calling_session, mcp_governed_caller, mcp_workflow_confirmation, mcp_workflow_tools
from app.services.mcp_connector_tools import CONNECTOR_MCP_TOOLS
from app.services.mcp_evidence_tools import MCP_EVIDENCE_TOOLS
from app.services.mcp_extra_tools import EXTRA_HANDLER_MCP_TOOLS
from app.services.mcp_governed_dispatch import CALLER_BOUND_MCP_TOOLS, GOVERNED_MCP_TOOLS
from app.services.platform_links import public_origin, session_link
from app.services.session_contracts.gateway_session import bound_gateway_session
from tests.guards._import_graph import app_sources, index_sources
from tests.guards.module_boundaries import BASELINE, graph_debt, python_edges

SERVICES = "app.services."
REMOVED = {
    "mcp_workflow_confirmation": {"knowledge", "mcp_governed_knowledge"},
    "mcp_workflow_run_session": {"knowledge", "mcp_governed_knowledge"},
    "mcp_workflow_run_tools": {"mcp_governed_knowledge"},
    "mcp_workflow_tools": {"knowledge", "mcp_extra_tools", "mcp_governed_knowledge"},
}
CONTRACTS = {"mcp_evidence_tools", "mcp_governed_caller", "platform_links", "session_contracts"}


@pytest.fixture(scope="module")
def package_graph():
    graph, _private = python_edges(index_sources(app_sources()))
    return graph


@pytest.mark.parametrize("module", [mcp_calling_session, mcp_workflow_confirmation, mcp_workflow_tools])
def test_the_caller_type_comes_from_its_owner(module):
    assert module.McpCaller is mcp_governed_caller.McpCaller


@pytest.mark.parametrize("source", sorted(REMOVED))
def test_the_removed_edges_stay_gone(source, package_graph):
    assert not {SERVICES + target for target in REMOVED[source]} & package_graph[SERVICES + source]


def test_the_contracts_are_in_no_cycle_and_the_workflow_modules_add_no_cyclic_edge(package_graph):
    current = graph_debt(package_graph)
    cyclic = {name for item in current for name in item.removeprefix("cycle ").split(" -> ")}
    assert not cyclic & {SERVICES + name for name in CONTRACTS}
    known = set(BASELINE.read_text().splitlines())
    assert not {item for item in current if SERVICES + "mcp_workflow_" in item and f"python {item}" not in known}


def test_every_listed_evidence_tool_is_served_over_mcp():
    assert MCP_EVIDENCE_TOOLS <= {*GOVERNED_MCP_TOOLS, *CALLER_BOUND_MCP_TOOLS, *EXTRA_HANDLER_MCP_TOOLS}
    assert set(CONNECTOR_MCP_TOOLS) | {"knowledge_sources", "web_search", "ops_chain"} <= MCP_EVIDENCE_TOOLS
    assert not {"memory_remember", "knowledge_feedback"} & MCP_EVIDENCE_TOOLS


@pytest.mark.parametrize(("raw", "origin"), [
    ("https://octryx.example.test/", "https://octryx.example.test"),
    ("http://[::1]:8000", "http://[::1]:8000"),
    ("", None),
    ("ftp://octryx.example.test", None),
    ("https://user:secret@octryx.example.test", None),
    ("https://octryx.example.test/path", None),
    ("https://octryx.example.test:bad", None),
])
def test_only_a_plain_web_origin_makes_links(raw, origin):
    assert public_origin(raw) == origin


def test_a_session_link_opens_the_chat():
    assert session_link("https://octryx.example.test", "s-1") == "https://octryx.example.test/chat?session_id=s-1"


async def test_a_session_key_names_only_the_own_gateway_session_of_the_workspace(db):
    owner, other = (User(username=f"gateway-{uuid.uuid4().hex[:8]}", email=f"{uuid.uuid4().hex[:8]}@example.test",
                         password_hash="x") for _ in range(2))
    project = Project(name=f"gateway-{uuid.uuid4().hex[:8]}")
    db.add_all([owner, other, project])
    await db.flush()
    key = str(uuid.uuid4())
    session = Session(user_id=owner.id, project_id=project.id, agent_type="external_agent",
                      metadata_={"gateway_session_key": key})
    db.add(session)
    await db.flush()

    async def bound(user_id: str, workspace_id: str, session_key: str | None) -> Session | None:
        return await bound_gateway_session(db, user_id=user_id, workspace_id=workspace_id, session_key=session_key)

    assert await bound(owner.id, project.id, key) is session
    assert await bound(other.id, project.id, key) is None
    assert await bound(owner.id, str(uuid.uuid4()), key) is None
    assert await bound(owner.id, project.id, "not-a-key") is None
    assert await bound(owner.id, project.id, None) is None
