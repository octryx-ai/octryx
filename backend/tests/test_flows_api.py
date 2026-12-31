from __future__ import annotations

import uuid

import pytest
from sqlalchemy import func, select

from app.models import FlowDefinition, FlowDefinitionVersion, Project, Task, UsageEvent, UserProject, WorkflowRun
from app.models.project.task import WORKFLOW_RUN_BINDING
from tests.devices.device_support import member_with_headers
from tests.flow_support import SOURCE, connect, gateway_model, tickets  # noqa: F401 - fixtures

FLOWS = "/api/v1/team-flows"
SCHEDULE = {"cron": "0 8 * * mon-fri", "timezone": "Europe/Zurich"}


def _body(workspace_id: str, **extra) -> dict:
    return {"workspace_id": workspace_id, "name": "Team daily", "template": "daily_brief", "schedule": SCHEDULE,
            "params": {"sources": [{"step": "yesterday", "title": "Yesterday", "source": SOURCE,
                                    "query": {"since": "2026-11-27T00:00:00Z"}}]}, **extra}


async def _person(client, db, role: str) -> tuple[object, dict, str]:
    project = (await db.execute(select(Project).where(Project.name == "acme-orders"))).scalar_one()
    user, headers = await member_with_headers(client, db, f"flow-{role}-{uuid.uuid4().hex[:6]}")
    db.add(UserProject(user_id=user.id, project_id=project.id, role=role))
    await connect(db, project.id)
    return user, headers, project.id


async def _counts(db) -> tuple[int, int]:
    flows = await db.scalar(select(func.count()).select_from(Task).where(Task.dispatch_binding == WORKFLOW_RUN_BINDING))
    return flows, await db.scalar(select(func.count()).select_from(FlowDefinition))


@pytest.mark.asyncio
async def test_a_member_makes_a_scheduled_daily_brief_as_one_flow_and_publishes_it_alone(client, db, tickets):  # noqa: F811
    user, headers, workspace_id = await _person(client, db, "member")
    created = await client.post(FLOWS, json=_body(workspace_id), headers=headers)
    assert created.status_code == 201, created.text
    flow = created.json()["flow"]
    assert (flow["schedule"], flow["active"], flow["month_cost_usd"], flow["budget"]) == (SCHEDULE, True, 0.0, {})
    assert flow["next_run_at"].endswith(("+01:00", "+02:00"))  # 08:00 in Zurich, not in the server's zone
    task = await db.get(Task, flow["id"])
    assert (task.schedule, task.owner_id, task.dispatch_binding) == (
        "TZ=Europe/Zurich 0 8 * * mon-fri", user.id, WORKFLOW_RUN_BINDING)
    version = (await db.execute(select(FlowDefinitionVersion).join(FlowDefinition).where(
        FlowDefinition.key == flow["workflow_key"]))).scalar_one()
    assert (version.status, version.published_by) == ("published", user.id)  # read-only shape: its author publishes
    listed = (await client.get(FLOWS, params={"workspace_id": workspace_id}, headers=headers)).json()["flows"]
    assert [item["id"] for item in listed] == [flow["id"]]
    sources = (await client.get(f"{FLOWS}/sources", params={"workspace_id": workspace_id}, headers=headers)).json()
    assert {"key": SOURCE, "title": SOURCE, "external": False, "bound": True, "available": True,
            "settings": {}, "built_in": False, "query_fields": None} in sources["sources"]
    assert {"jira", "jsm", "servicenow"} <= {source["key"] for source in sources["sources"]}


@pytest.mark.asyncio
async def test_run_now_runs_the_flow_and_its_history_and_monthly_cost_show_on_the_flow(
    client, db, tickets, gateway_model,  # noqa: F811
):
    _user, headers, workspace_id = await _person(client, db, "member")
    flow = (await client.post(FLOWS, json=_body(workspace_id), headers=headers)).json()["flow"]
    ran = await client.post(f"{FLOWS}/{flow['id']}/run", headers=headers)
    assert ran.status_code == 200, ran.text
    run = await db.get(WorkflowRun, ran.json()["run_id"])
    assert (run.current_node_id, run.status) == ("approve", "waiting")
    # SQLite stores any length; PostgreSQL refused the 65-character id and the whole run with it.
    recorded = (await db.execute(select(UsageEvent.request_id).where(
        UsageEvent.dispatch_owner == "workflow_run_compose"))).scalars().all()
    assert recorded and all(len(item) <= UsageEvent.__table__.c.request_id.type.length for item in recorded), recorded
    await db.execute(UsageEvent.__table__.update().where(UsageEvent.dispatch_owner == "workflow_run_compose")
                     .values(cost=0.25))
    shown = (await client.get(f"{FLOWS}/{flow['id']}", headers=headers)).json()["flow"]
    assert [item["id"] for item in shown["runs"]] == [run.id] and shown["month_cost_usd"] == 0.25


@pytest.mark.asyncio
async def test_a_cap_an_admin_set_stops_the_next_brief_before_any_model_call(client, db, tickets, gateway_model):  # noqa: F811
    _member, member_headers, workspace_id = await _person(client, db, "member")
    _admin, admin_headers, _ = await _person(client, db, "admin")
    flow = (await client.post(FLOWS, json=_body(workspace_id), headers=member_headers)).json()["flow"]
    refused = await client.patch(f"{FLOWS}/{flow['id']}", json={"budget": {"max_cost_per_month_usd": 0.1}},
                                 headers=member_headers)
    assert refused.status_code == 403 and refused.json()["detail"]["code"] == "workspace_admin_required"
    capped = await client.patch(f"{FLOWS}/{flow['id']}", json={"budget": {"max_cost_per_month_usd": 0.1}},
                                headers=admin_headers)
    assert capped.json()["flow"]["budget"] == {"max_cost_per_month_usd": 0.1}
    first = (await client.post(f"{FLOWS}/{flow['id']}/run", headers=member_headers)).json()["run_id"]
    await db.execute(UsageEvent.__table__.update().where(UsageEvent.request_id.like(f"%:{first}:%")).values(cost=0.2))
    calls = len(gateway_model.calls)
    second = await db.get(WorkflowRun, (await client.post(f"{FLOWS}/{flow['id']}/run",
                                                          headers=member_headers)).json()["run_id"])
    assert second.current_node_id == "stopped" and len(gateway_model.calls) == calls


@pytest.mark.asyncio
async def test_who_may_make_flows_follows_the_workspace_rule_and_a_refusal_leaves_nothing(client, db, tickets):  # noqa: F811
    _member, member_headers, workspace_id = await _person(client, db, "member")
    _viewer, viewer_headers, _ = await _person(client, db, "viewer")
    _admin, admin_headers, _ = await _person(client, db, "admin")
    before = await _counts(db)
    for headers in (viewer_headers,):
        refused = await client.post(FLOWS, json=_body(workspace_id), headers=headers)
        assert refused.status_code == 403 and refused.json()["detail"]["code"] == "flow_author_required"
    assert (await client.put(f"{FLOWS}/settings", params={"workspace_id": workspace_id}, json={"authors": "admins"},
                             headers=member_headers)).status_code == 403
    assert (await client.put(f"{FLOWS}/settings", params={"workspace_id": workspace_id}, json={"authors": "admins"},
                             headers=admin_headers)).json() == {"authors": "admins"}
    refused = await client.post(FLOWS, json=_body(workspace_id), headers=member_headers)
    assert refused.status_code == 403 and "admins" in refused.json()["detail"]["message"]
    for bad in ({"schedule": {"cron": "0 8 * * mon-fri", "timezone": "Mars/Olympus"}},
                {"params": {"sources": []}},
                {"params": {"sources": [{"step": "a", "source": "not_connected"}]}},
                {"budget": {"max_cost_per_month_usd": "nan"}}, {"budget": {"max_cost_per_month_usd": "inf"}},
                {"others_may_run": "yes"}, {"project_id": workspace_id + "-other"}):
        assert (await client.post(FLOWS, json=_body(workspace_id, **bad), headers=admin_headers)).status_code == (
            404 if "project_id" in bad else 422), bad
    unnamed = await client.post(FLOWS, json={**_body(workspace_id), "workspace_id": None, "name": ""},
                                headers=admin_headers)
    assert unnamed.status_code == 404  # the Workspace is checked before the body
    capped = await client.post(FLOWS, json=_body(workspace_id, budget={"max_cost_per_month_usd": 1}),
                               headers=member_headers)
    assert capped.status_code == 403  # a cap is an admin's
    assert await _counts(db) == before


@pytest.mark.asyncio
async def test_an_outsider_gets_the_same_404_body_for_an_unknown_and_a_foreign_flow(client, db, tickets):  # noqa: F811
    _member, member_headers, workspace_id = await _person(client, db, "member")
    flow = (await client.post(FLOWS, json=_body(workspace_id), headers=member_headers)).json()["flow"]
    _outsider, outsider_headers = await member_with_headers(client, db, f"flow-out-{uuid.uuid4().hex[:6]}")
    answers = [await client.get(path, headers=outsider_headers) for path in (f"{FLOWS}/{flow['id']}",
                                                                             f"{FLOWS}/no-such-flow")]
    assert [(answer.status_code, answer.json()["detail"]) for answer in answers] == [
        (404, {"code": "flow_not_found", "message": "No such flow."})] * 2
    assert (await client.get(FLOWS, params={"workspace_id": workspace_id},
                             headers=outsider_headers)).status_code == 404


@pytest.mark.asyncio
async def test_removing_a_flow_removes_its_schedule_and_keeps_its_runs(client, db, tickets, gateway_model):  # noqa: F811
    _member, headers, workspace_id = await _person(client, db, "member")
    flow = (await client.post(FLOWS, json=_body(workspace_id), headers=headers)).json()["flow"]
    run_id = (await client.post(f"{FLOWS}/{flow['id']}/run", headers=headers)).json()["run_id"]
    assert (await client.delete(f"{FLOWS}/{flow['id']}", headers=headers)).json() == {"removed": True}
    assert await db.get(Task, flow["id"]) is None and await db.get(WorkflowRun, run_id) is not None
    definition = (await db.execute(select(FlowDefinition).where(FlowDefinition.key == flow["workflow_key"]))).scalar_one()
    assert definition.is_active is False


def test_only_the_closed_read_only_shape_is_self_publishable_and_the_generic_path_keeps_four_eyes(tickets):  # noqa: F811
    from app.services.flow_publish_review import needs_four_eyes
    from app.services.flows.templates import template_definition
    from app.services.workflow_runs.self_publish import self_publishable

    brief = template_definition("daily_brief", {"sources": [{"step": "a", "source": SOURCE}]})
    assert self_publishable(brief)
    assert needs_four_eyes(FlowDefinitionVersion(definition_json=brief, runtime_settings={}))  # generic path unchanged

    def changed(node_id: str, **config) -> dict:
        nodes = [{**node, "config": {**node.get("config", {}), **config}} if node["id"] == node_id else node
                 for node in brief["nodes"]]
        return {**brief, "nodes": nodes}

    for definition in (changed("done", work_state="done"), changed("done", routing={"to": "x"}),
                       changed("approve", subject="publication"), changed("a", action="jira.comment"),
                       {**brief, "nodes": [*brief["nodes"], {"id": "w", "type": "phase", "config": {}}]},
                       {**brief, "nodes": [*brief["nodes"], {"id": "d", "type": "decision", "config": {}}]}):
        assert not self_publishable(definition)


def test_a_schedule_names_its_own_zone_and_a_bad_zone_is_refused():
    from datetime import UTC, datetime

    from app.scheduler.dispatch.cron_schedule import build_cron_trigger, check_cron_syntax, split_zone

    assert split_zone("TZ=Europe/Zurich 0 8 * * mon-fri") == ("0 8 * * mon-fri", "Europe/Zurich")
    assert split_zone("0 8 * * *") == ("0 8 * * *", None)
    fire = build_cron_trigger("TZ=Europe/Zurich 0 8 * * mon-fri").get_next_fire_time(
        None, datetime(2026, 11, 30, 6, 0, tzinfo=UTC))
    assert fire.astimezone(UTC) == datetime(2026, 11, 30, 7, 0, tzinfo=UTC)  # 08:00 CET on a Monday
    assert check_cron_syntax("TZ=Mars/Olympus 0 8 * * *")[1].code == "cron_timezone_invalid"


@pytest.mark.asyncio
async def test_only_the_author_and_workspace_admins_change_a_flow_and_others_run_it_only_when_allowed(
    client, db, tickets, gateway_model,  # noqa: F811
):
    _author, author_headers, workspace_id = await _person(client, db, "member")
    _other, other_headers, _ = await _person(client, db, "member")
    _admin, admin_headers, _ = await _person(client, db, "admin")
    flow = (await client.post(FLOWS, json=_body(workspace_id), headers=author_headers)).json()["flow"]
    seen = (await client.get(f"{FLOWS}/{flow['id']}", headers=other_headers)).json()["flow"]
    assert (seen["may_change"], seen["may_run"]) == (False, False)
    for method, path, body in (("PATCH", "", {"active": False}), ("DELETE", "", None), ("POST", "/run", None)):
        refused = await client.request(method, f"{FLOWS}/{flow['id']}{path}", json=body, headers=other_headers)
        assert refused.status_code == 403, (method, path)
    assert (await client.patch(f"{FLOWS}/{flow['id']}", json={"active": "true"}, headers=author_headers)).status_code == 422
    allowed = await client.patch(f"{FLOWS}/{flow['id']}", json={"others_may_run": True}, headers=author_headers)
    assert allowed.json()["flow"]["others_may_run"] is True
    assert (await client.post(f"{FLOWS}/{flow['id']}/run", headers=other_headers)).status_code == 200
    paused = await client.patch(f"{FLOWS}/{flow['id']}", json={"active": False}, headers=admin_headers)
    assert paused.json()["flow"]["active"] is False


@pytest.mark.asyncio
async def test_a_generic_action_never_claims_to_be_a_flow_and_a_malformed_one_never_breaks_the_page(
    client, db, auth_headers,
):
    _member, headers, workspace_id = await _person(client, db, "member")
    claimed = await client.post("/api/v1/tasks", headers=auth_headers, json={
        "name": "decoy", "project_id": workspace_id, "dispatch_binding": "task_definition",
        "config": {"flow": {"budget": {}}}})
    assert claimed.status_code == 422 and claimed.json()["detail"]["code"] == "action_flow_reserved"
    db.add(Task(id=str(uuid.uuid4()), project_id=workspace_id, name="broken", task_type="agent_run",
                config={"flow": {"template": "daily_brief"}}, owner_id=_member.id, dispatch_binding=WORKFLOW_RUN_BINDING))
    await db.flush()
    listed = await client.get(FLOWS, params={"workspace_id": workspace_id}, headers=headers)
    assert listed.status_code == 200 and [item["name"] for item in listed.json()["flows"]] == ["broken"]


@pytest.mark.asyncio
async def test_a_flows_workflow_is_never_started_on_a_work_item_so_its_stop_moves_none(client, db, tickets):  # noqa: F811
    from app.models import User
    from app.services.workflow_runs.records import WorkflowRunError, new_chat_session, start_run
    from tests.secure_work_coding_execution_support import _work_item

    user, headers, workspace_id = await _person(client, db, "member")
    flow = (await client.post(FLOWS, json=_body(workspace_id), headers=headers)).json()["flow"]
    item = await _work_item(db, source_key="ACME-901")
    item.project_id = workspace_id
    await db.flush()
    person = await db.get(User, user.id)
    with pytest.raises(WorkflowRunError) as refused:
        await start_run(db, user=person, workflow_key=flow["workflow_key"], project_id=workspace_id,
                        work_item_id=item.id, session=await new_chat_session(db, person, workspace_id))
    assert (refused.value.code, refused.value.status_code) == ("flow_takes_no_work_item", 422)
    assert item.work_state == "ready_for_implementation"
