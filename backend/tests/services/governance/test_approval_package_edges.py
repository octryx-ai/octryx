"""Approvals, decisions, previews and the tool gate reach their callers only through what the process start supplies."""

from __future__ import annotations

import pytest

from app.services.approval import ports
from app.services.named_connections.descriptors import DESCRIPTORS
from app.services.tool_approval.gate import enforce_tool_approval
from app.services.tool_approval.previews import chat_write_preview
from app.services.workflow_runs.approvals import approval_ports, claim_waiting_run, on_approval_decided
from app.tool_contracts.connector_labels import connector_label
from app.tool_contracts.context import ToolContext
from app.tool_contracts.tool_texts import approved_tool_name, tool_approval_action
from tests.guards._import_graph import app_sources, index_sources
from tests.guards.module_boundaries import BASELINE, graph_debt, python_edges
from tests.services.governance.test_standing_tool_approvals import _session, _workspace

SERVICES = "app.services."
REMOVED = (
    ("app.agent.runtime", SERVICES + "decisions"),
    (SERVICES + "approval", SERVICES + "workflow_runs"),
    (SERVICES + "approval", SERVICES + "prompt_catalog"),
    (SERVICES + "approval", SERVICES + "session"),
    (SERVICES + "approval", SERVICES + "named_connections"),
    (SERVICES + "decisions", SERVICES + "approval"),
    (SERVICES + "change_preview", SERVICES + "approval"),
    (SERVICES + "change_preview", SERVICES + "rest_connector"),
    (SERVICES + "change_preview", "app.tools"),
    (SERVICES + "tool_approval", "app.tools"),
    (SERVICES + "proactive_teams", "app.tools"),
)
EDITED = frozenset({"app.agent.runtime", "app.ai_marker_lines", "app.tool_contracts", "app.tools", "app.graph_setup",
                    *(SERVICES + name for name in (
                        "approval", "attention", "change_preview", "decisions", "named_connections",
                        "proactive_teams", "session", "tool_approval"))})


@pytest.fixture(scope="module")
def graph() -> dict[str, set[str]]:
    return python_edges(index_sources(app_sources()))[0]


@pytest.mark.parametrize(("source", "target"), REMOVED)
def test_the_edge_is_gone(graph, source, target):
    assert target in graph and target not in graph[source]


def test_no_edited_package_gained_a_cyclic_edge(graph):
    known = set(BASELINE.read_text(encoding="utf-8").splitlines())
    added = {edge for edge in graph_debt(graph) if edge.split()[1] in EDITED and f"python {edge}" not in known}
    assert added == set()


def test_approval_handlers_are_available_without_application_start():
    assert approval_ports() == ports.ApprovalPorts(
        claim_waiting_run, on_approval_decided,
    )


def test_reply_processing_requires_the_callers_tool_lookup():
    from inspect import Parameter, signature

    from app.services.proactive_teams.reply_handler import process_proactive_reply

    lookup = signature(process_proactive_reply).parameters["reply_tool"]
    assert lookup.kind is Parameter.KEYWORD_ONLY
    assert lookup.default is Parameter.empty


@pytest.mark.asyncio
async def test_a_card_that_needs_the_tools_preview_is_never_built_without_it(db, monkeypatch):
    from app.services.tool_approval import gate

    project, owner, _member = await _workspace(db)
    session = await _session(db, project, owner)
    context = ToolContext(user_id=owner.id, project_ids=[project.id], roles=[], session_id=session.id, db=db,
                          project_config={"approval_policy": {"require_for_tools": ["rest__crm__create"]}})
    monkeypatch.setattr(gate, "_is_rest_write", lambda _name: True)
    with pytest.raises(ValueError, match="needs the tool's own preview"):
        await enforce_tool_approval("rest__crm__create", {"name": "x"}, context)


@pytest.mark.asyncio
async def test_the_chat_card_shows_the_supplied_preview():
    async def own(tool_name, params, _context):
        return {"title": f"Own title of {tool_name}", "details": [f"body: {params['body']}"], "fields_shown": True}

    context = ToolContext(user_id="u", project_ids=[], roles=[], session_id=None, project_config={}, db=None)
    shown = await chat_write_preview("rest__crm__create", {"body": "hello"}, context, tool_preview=own)
    assert shown["title"] == "Own title of rest__crm__create" and "body: hello" in shown["details"]


def test_a_connector_has_one_label_on_its_page_and_on_the_card():
    labels = {name: descriptor.label for name, descriptor in DESCRIPTORS.items()}
    assert labels == {name: connector_label(name) for name in DESCRIPTORS}
    assert (labels["gcp"], labels["servicenow"], connector_label(" JIRA ")) == ("Google Cloud", "ServiceNow", "Jira")
    assert connector_label("some_new-system") == "Some New System"


def test_an_approval_action_names_its_tool():
    assert approved_tool_name(tool_approval_action("run_cli_command")) == "run_cli_command"
    assert approved_tool_name("Publish routing policy") == ""
