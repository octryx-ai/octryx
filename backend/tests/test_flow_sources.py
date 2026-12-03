from __future__ import annotations

import uuid

import pytest
from sqlalchemy import select

import app.tools.registry as registry
from app.models import Project
from app.services.flows.templates import template_definition
from app.services.workflow_runs.records import new_chat_session, start_run
from app.services.workflow_runs.sources.contract import SourceContractError, minutes_ago, normalized_query
from app.services.workflow_runs.sources.jira import jql
from app.services.workflow_runs.sources.servicenow import encoded_query
from tests.flow_support import SOURCE, connect, gateway_model, tickets  # noqa: F401 - fixtures
from tests.jira_task_list_support import DcJira, dc_config, dc_issue, use_transport
from tests.phased_workflow_fixtures import admin_user, publish_phased, run_workspace
from tests.test_flows_api import FLOWS, _body, _person

SOURCES = f"{FLOWS}/sources"
JIRA_ANSWER = {"max_results": 2, "results": [
    {"ticket_id": "OPS-7", "summary": "Payment page times out", "status": "In Progress", "assignee": "Ann",
     "reporter": "Acme buyer", "issue_type": "Bug", "priority": "High", "created": "2026-11-28T09:00:00.000+0100",
     "updated": "2026-11-29T16:00:00.000+0100", "source_url": "https://jira.example.test/browse/OPS-7"},
    {"ticket_id": "OPS-8", "summary": "", "status": "Open", "issue_type": "Task"}]}
SNOW_ANSWER = {"records": [{
    "sys_id": "a" * 32, "number": "INC0000042", "short_description": "VPN drops",
    "state": {"display_value": "In Progress", "value": "2"}, "assigned_to": "Ben", "caller_id": "Acme desk",
    "priority": "2 - High", "source_url": "https://servicenow.test/x",
    # The integration user reads dates in a European format and zone; only the stored value is UTC.
    "sys_updated_on": {"display_value": "29.11.2026 16:00:00", "value": "2026-11-29 15:00:00"}}]}


@pytest.fixture
def connector(monkeypatch):
    calls, answers = [], {}

    async def execute(tool, arguments, context):
        calls.append((tool, arguments, context))
        return answers[tool]

    monkeypatch.setattr(registry, "execute_tool_with_plugins", execute)
    return calls, answers


async def _gathered(db, source: str, settings: dict | None, query: dict,
                    workspace_id: str | None = None) -> tuple[object, object]:
    admin = await admin_user(db)
    workspace_id = workspace_id or await run_workspace(db, admin)
    if settings is not None:
        await connect(db, workspace_id, source, settings)
    definition = template_definition("daily_brief", {"approval": False, "sources": [
        {"step": "desk", "source": source, "query": query}]})
    run = await start_run(db, user=admin, workflow_key=await publish_phased(db, definition), project_id=workspace_id,
                          session=await new_chat_session(db, admin, workspace_id))
    return admin, run


@pytest.mark.asyncio
async def test_a_workspace_admin_connects_a_source_with_its_settings_and_members_only_see_it(client, db, tickets):  # noqa: F811
    _member, member_headers, workspace_id = await _person(client, db, "member")
    _admin, admin_headers, _ = await _person(client, db, "admin")
    put = lambda body, headers: client.put(SOURCES, params={"workspace_id": workspace_id}, json=body, headers=headers)  # noqa: E731
    assert (await put({"source": "jira", "bound": True, "settings": {"project_key": "ops"}}, member_headers)
            ).status_code == 403
    for bad, code in (({"source": "jira", "bound": True, "settings": {"project_key": "o p s"}}, "source_settings_invalid"),
                      ({"source": "nowhere", "bound": True}, "unknown_source"),
                      ({"source": "jira", "bound": "yes"}, "flow_field_invalid")):
        refused = await put(bad, admin_headers)
        assert (refused.status_code, refused.json()["detail"]["code"]) == (422, code)
    connected = (await put({"source": "jira", "bound": True, "settings": {"project_key": "ops"}}, admin_headers)).json()
    assert {"key": "jira", "title": "Jira", "external": False, "bound": True, "available": True,
            "settings": {"project_key": "OPS"}, "built_in": False, "query_fields": None} in connected["sources"]
    listed = (await client.get(SOURCES, params={"workspace_id": workspace_id}, headers=member_headers)).json()
    assert listed["may_connect"] is False
    assert {(row["key"], row["bound"], row["external"]) for row in listed["sources"]} >= {
        ("jira", True, False), ("jsm", False, True), ("servicenow", False, True)}
    await put({"source": "jira", "bound": False}, admin_headers)
    await connect(db, workspace_id, "uninstalled_feed")
    assert (await put({"source": "uninstalled_feed", "bound": False}, admin_headers)).status_code == 200
    project = (await db.execute(select(Project).where(Project.id == workspace_id))).scalar_one()
    await db.refresh(project)
    assert not {"jira", "uninstalled_feed"} & set(project.config["flows"]["sources"])
    stale = _body(workspace_id)
    stale["params"]["sources"][0]["query"] = {"since": "yesterday"}
    refused = await client.post(FLOWS, json=stale, headers=member_headers)
    assert refused.status_code == 422 and "since and until" in refused.json()["detail"]["message"]


@pytest.mark.asyncio
async def test_a_flow_names_only_connected_sources_and_a_run_stops_once_its_source_is_disconnected(
    client, db, tickets, gateway_model,  # noqa: F811
):
    _member, headers, workspace_id = await _person(client, db, "member")
    body = _body(workspace_id)
    body["params"]["sources"].append({"step": "desk", "source": "servicenow"})
    refused = await client.post(FLOWS, json=body, headers=headers)
    assert (refused.status_code, refused.json()["detail"]["code"]) == (422, "flow_source_unbound")
    assert "servicenow" in refused.json()["detail"]["message"]
    flow = (await client.post(FLOWS, json=_body(workspace_id), headers=headers)).json()["flow"]
    _admin, admin_headers, _ = await _person(client, db, "admin")
    await client.put(SOURCES, params={"workspace_id": workspace_id}, json={"source": SOURCE, "bound": False},
                     headers=admin_headers)
    started = (await client.post(f"{FLOWS}/{flow['id']}/run", headers=headers)).json()
    read = (await client.get(f"{FLOWS}/{flow['id']}", headers=headers)).json()["flow"]
    assert [(run["id"], run["status"], run["outcome"]) for run in read["runs"]] == [
        (started["run_id"], "completed", "blocked")]
    assert tickets == []  # the source was never read


@pytest.mark.asyncio
async def test_jira_reads_the_bound_project_through_the_connector_as_the_runs_requester(db, connector, gateway_model):  # noqa: F811
    calls, answers = connector
    answers["search_jira_tickets"] = JIRA_ANSWER
    admin, run = await _gathered(db, "jira", {"project_key": "OPS"}, {"since": "-24h", "status": 'In "Progress"'})
    [(tool, arguments, context)] = calls
    assert tool == "search_jira_tickets" and arguments["start_at"] == 0
    assert arguments["jql"] == ('project = "OPS" AND updated >= -1440m AND status = "In \\"Progress\\"" '
                                "ORDER BY updated DESC")
    assert (context.user_id, context.project_ids) == (admin.id, [run.project_id])
    assert context.run_capability["class"] == "read_only"
    gathered = run.context["gathered"]["desk"]
    assert [(item["id"], item["title"], item["customer"]) for item in gathered["items"]] == [
        ("OPS-7", "Payment page times out", None), ("OPS-8", "OPS-8", None)]
    assert gathered["items"][0]["link"] == "https://jira.example.test/browse/OPS-7"
    assert gathered["items"][0]["raw"] == {"priority": "High", "reporter": "Acme buyer"}
    assert gathered["next_cursor"] == "2"


@pytest.mark.asyncio
async def test_a_service_desk_names_the_customer_and_servicenow_reads_its_bound_table(db, connector, gateway_model):  # noqa: F811
    calls, answers = connector
    answers.update({"search_jira_tickets": JIRA_ANSWER, "list_servicenow_records": SNOW_ANSWER})
    _admin, desk = await _gathered(db, "jsm", {"project_key": "HELP"}, {})
    assert desk.context["gathered"]["desk"]["items"][0]["customer"] == "Acme buyer"
    assert desk.context["gathered"]["desk"]["external"] is True
    assert all(item["external"] for item in desk.context["gathered"]["desk"]["items"])
    _admin, snow = await _gathered(db, "servicenow", {"table": "incident"}, {"since": "-2h", "text": "VPN"})
    tool, arguments, _context = calls[-1]
    assert tool == "list_servicenow_records" and arguments["table"] == "incident"
    assert arguments["query"] == ("sys_updated_onRELATIVEGT@minute@ago@120^short_descriptionLIKEVPN"
                                  "^ORDERBYDESCsys_updated_on")
    assert arguments["display_value"] == "all"
    [item] = snow.context["gathered"]["desk"]["items"]
    assert (item["id"], item["status"], item["customer"], item["kind"], item["updated_at"]) == (
        "INC0000042", "In Progress", "Acme desk", "incident", "2026-11-29T15:00:00+00:00")


async def _jira_workspace(db, monkeypatch, allowed: list[str], issues: list[dict]) -> tuple[DcJira, str]:
    from app.models import BuiltInToolConfig

    jira = DcJira(issues)
    use_transport(monkeypatch, jira.transport())
    workspace_id = await run_workspace(db, await admin_user(db))
    db.add(BuiltInToolConfig(tool_name="jira", project_id=workspace_id, config=dc_config(allowed), is_active=True))
    await db.flush()
    return jira, workspace_id


@pytest.mark.asyncio
async def test_a_project_the_workspaces_jira_connection_does_not_allow_stops_the_flow_instead_of_reading_nothing(
    client, db, monkeypatch, gateway_model,  # noqa: F811
):
    jira, workspace_id = await _jira_workspace(db, monkeypatch, ["WEB"], [])
    _admin, run = await _gathered(db, "jira", {"project_key": "OPS"}, {}, workspace_id)
    assert run.current_node_id == "stopped" and run.outcome == "blocked"
    assert run.context["actions"]["desk"]["reason"] == "The Workspace's Jira connection does not allow the project 'OPS'."
    assert "gathered" not in dict(run.context or {}) and gateway_model.calls == [] and jira.requests == []
    project = await db.get(Project, workspace_id)
    refused = await _bind_refusal(db, project)
    assert refused == ("source_not_allowed", "The Workspace's Jira connection does not allow the project 'OPS'.")


async def _bind_refusal(db, project) -> tuple[str, str]:
    from fastapi import HTTPException

    from app.services.flows.sources import change_binding

    with pytest.raises(HTTPException) as refused:
        await change_binding(db, project, {"source": "jira", "bound": True, "settings": {"project_key": "OPS"}})
    return refused.value.detail["code"], refused.value.detail["message"]


@pytest.mark.asyncio
async def test_an_allowed_project_is_read_through_the_real_jira_search_with_its_own_project_clause(
    db, monkeypatch, gateway_model,  # noqa: F811
):
    jira, workspace_id = await _jira_workspace(db, monkeypatch, ["OPS"], [dc_issue("OPS-1")])
    _admin, run = await _gathered(db, "jira", {"project_key": "OPS"}, {"since": "-24h"}, workspace_id)
    [item] = run.context["gathered"]["desk"]["items"]
    assert (item["id"], item["title"], item["assignee"]) == ("OPS-1", "DC issue OPS-1", "Jane Doe")
    [search] = [request for request in jira.requests if request["path"] == "/rest/api/2/search"]
    assert 'project = "OPS" AND updated >= -1440m' in search["query"]["jql"][0]


def test_query_values_cannot_leave_their_condition_and_windows_are_relative():
    with pytest.raises(SourceContractError):
        encoded_query({"text": "x^NQactive=true"})
    with pytest.raises(SourceContractError):
        jql("OPS", {"assignee": "ann\nOR project = SECRET"})
    assert jql("OPS", {"text": 'a" OR project = "SECRET'}) == (
        'project = "OPS" AND text ~ "a\\" OR project = \\"SECRET" ORDER BY updated DESC')
    assert (minutes_ago("-1d"), minutes_ago("-90m"), minutes_ago(None)) == (1440, 90, None)
    with pytest.raises(SourceContractError):
        normalized_query({"since": "yesterday"})
    for refused in ({"text": " JavaScript:gs.getUser()"}, {"status": "javascript:1"}):
        with pytest.raises(SourceContractError):
            encoded_query(refused)
    from app.services.workflow_runs.sources.jira import _start

    with pytest.raises(SourceContractError):
        _start("\u00b2")  # a superscript two is a digit to str.isdigit, not a page offset


@pytest.mark.asyncio
async def test_a_source_bound_in_a_private_workspace_is_neither_visible_nor_usable_from_another_workspace(
    client, db, auth_headers, gateway_model,  # noqa: F811
):
    from app.services.project.private_workspace import ensure_private_workspace
    from app.services.workflow_runs.sources.contract import register_source, unregister_source
    from tests.devices.device_support import member_with_headers

    reads = []

    async def desk_feed(_db, request):
        reads.append(request.workspace_id)
        return {"items": []}

    register_source("desk_feed", desk_feed)
    try:
        owner, owner_headers = await member_with_headers(client, db, f"flow-own-{uuid.uuid4().hex[:6]}")
        private = (await ensure_private_workspace(db, owner)).id
        await db.commit()
        bound = await client.put(SOURCES, params={"workspace_id": private}, headers=owner_headers,
                                 json={"source": "desk_feed", "bound": True})
        assert bound.status_code == 200, bound.text  # the owner admins their own private Workspace
        _member, member_headers, shared = await _person(client, db, "member")
        _outsider, outsider_headers = await member_with_headers(client, db, f"flow-out-{uuid.uuid4().hex[:6]}")
        await db.commit()
        connect = {"source": "desk_feed", "bound": False}
        for workspace_id, headers in ((private, auth_headers), (private, member_headers), (shared, outsider_headers)):
            for method, extra in (("GET", {}), ("PUT", {"json": connect})):
                seen = await client.request(method, SOURCES, params={"workspace_id": workspace_id}, headers=headers,
                                            **extra)
                unknown = await client.request(method, SOURCES, params={"workspace_id": str(uuid.uuid4())},
                                               headers=headers, **extra)
                assert seen.status_code == 404 and seen.json()["detail"] == unknown.json()["detail"], (
                    workspace_id, method)
        project = await db.get(Project, private)
        await db.refresh(project)
        assert project.config["flows"]["sources"] == {"desk_feed": {}}
        body = _body(shared)
        body["params"]["sources"] = [{"step": "desk", "source": "desk_feed"}]
        refused = await client.post(FLOWS, json=body, headers=member_headers)
        assert (refused.status_code, refused.json()["detail"]["code"]) == (422, "flow_source_unbound")
        _admin, run = await _gathered(db, "desk_feed", None, {})
        assert run.current_node_id == "stopped" and run.context["actions"]["desk"]["reason"] == (
            "The source 'desk_feed' is not connected to this Workspace.")
        assert reads == []
    finally:
        unregister_source("desk_feed")
