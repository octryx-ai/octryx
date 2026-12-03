from __future__ import annotations

import json
from datetime import timedelta

import pytest

from app.models import WorkItem
from app.models.runtime.team_facts import TeamFactDaily
from app.services.flows.blocks import compile_blocks
from app.services.observability.team_facts import add_facts, customer_key
from app.services.observability.team_trends import TEAM, TEAM_KEY
from app.services.workflow_runs.records import new_chat_session, start_run
from app.time_utils import utc_now
from tests.flow_support import connect, gateway_model, tickets  # noqa: F401 - fixtures
from tests.phased_workflow_fixtures import admin_user, publish_phased, run_workspace
from tests.test_flows_api import FLOWS, SCHEDULE, _person

LONG_NAME = "Globex\nSupport " + "x" * 200
TRENDS_ONLY = [{"kind": "team_trends"}, {"kind": "compose", "instruction": "Write the month's team brief."},
               {"kind": "approval"}]


@pytest.mark.asyncio
async def test_a_flow_of_team_trends_and_a_brief_is_made(client, db, tickets):  # noqa: F811
    _member, headers, workspace_id = await _person(client, db, "member")

    made = await client.post(FLOWS, json={"workspace_id": workspace_id, "name": "Month in trends",
                                          "blocks": TRENDS_ONLY, "schedule": SCHEDULE}, headers=headers)

    assert made.status_code == 201, made.text
    refused = await client.post(FLOWS, json={"workspace_id": workspace_id, "name": "Nothing to write from",
                                             "blocks": TRENDS_ONLY[1:], "schedule": SCHEDULE}, headers=headers)
    assert refused.status_code == 422
    assert refused.json()["detail"]["message"] == (
        "'Write a brief' needs 'Read from a source' or 'Team trends' before it.")


async def _facts(db, workspace_id: str, rows) -> None:
    today = utc_now().date()
    for days_ago, kind, key, opened in rows:
        await add_facts(db, TeamFactDaily, workspace_id=workspace_id, day=today - timedelta(days=days_ago),
                        key={"subject_kind": kind, "subject_key": key, "item_kind": ""}, opened=opened)
    await db.commit()


async def _trends_run(db, rows) -> tuple[object, str]:
    admin = await admin_user(db)
    workspace_id = await run_workspace(db, admin)
    await connect(db, workspace_id, "jsm", {"project_key": "DESK"})
    for key, organization in (("DESK-1", {"id": "7", "name": "Acme Retail"}), ("DESK-2", {"id": "8", "name": LONG_NAME})):
        db.add(WorkItem(project_id=workspace_id, source_type="jira", source_key=key, source_project_key="DESK",
                        title="Printer on fire", issue_type="Service request", reporter="Lee Example",
                        source_fields_json={"organization": organization}))
    await _facts(db, workspace_id, rows(await customer_key(db, workspace_id, "jsm", requester="Lee Example")))
    run = await start_run(db, user=admin, workflow_key=await publish_phased(db, compile_blocks(TRENDS_ONLY)),
                          project_id=workspace_id, session=await new_chat_session(db, admin, workspace_id))
    return run, workspace_id


@pytest.mark.asyncio
async def test_a_brief_writes_from_the_team_trends_alone_and_never_from_a_persons_name(
    db, tickets, gateway_model,  # noqa: F811
):
    from app.services.flows.provenance import run_provenance

    gateway_model.answer = {"brief": "Opened items went up from 7 to 9."}

    run, _workspace_id = await _trends_run(db, lambda requester: [
        (40, TEAM, TEAM_KEY, 7), (5, TEAM, TEAM_KEY, 9), (40, "customer", "jsm:org:7", 3), (5, "customer", "jsm:org:7", 9),
        (5, "customer", "jsm:org:8", 6), (45, "requester", requester, 4)])

    composed = run.context["composed"]["compose_1"]
    assert (composed["brief"], composed["cited"], composed["from_trends"]) == (
        "Opened items went up from 7 to 9.", [], True)
    [call] = gateway_model.calls
    sent = json.loads(call["messages"][1]["content"])["team_trends"]
    assert sent["team"]["opened"] == {"now": 9, "before": 7}
    names = [row["customer"] for row in sent["customers"]]
    assert "Acme Retail" in names and any(name.startswith("A requester (") for name in names)
    [long_name] = [name for name in names if name.startswith("Globex")]
    assert "\n" not in long_name and len(long_name) <= 120 and long_name.endswith("…")
    assert "Lee" not in call["messages"][1]["content"]
    assert (run.current_node_id, run.status) == ("approval_1", "waiting")
    kinds = {item["kind"]: item for item in (await run_provenance(db, run))["activities"]}
    assert kinds["team_trends"]["customers"] == 3 and kinds["compose"]["from_trends"] is True


@pytest.mark.asyncio
async def test_empty_trends_write_no_brief_and_call_no_model(db, tickets, gateway_model):  # noqa: F811
    run, _workspace_id = await _trends_run(db, lambda _requester: [])

    assert gateway_model.calls == [] and "composed" not in dict(run.context or {})
    assert run.current_node_id == "stopped"
    assert "No team trends to write from" in run.context["actions"]["compose_1"]["reason"]


def test_the_graph_check_names_a_missing_brief_input_in_plain_words():
    from app.services.workflow_runs.data_flow import data_flow_errors
    from app.services.workflow_runs.graph import parse_phased_definition

    definition = compile_blocks(TRENDS_ONLY)
    trends = next(node["id"] for node in definition["nodes"] if node["id"].startswith("team_trends"))
    definition["nodes"] = [node for node in definition["nodes"] if node["id"] != trends]
    definition["edges"] = [{**edge, "source_node_id": "start"} if edge["source_node_id"] == trends else edge
                           for edge in definition["edges"] if edge["target_node_id"] != trends]

    [error] = data_flow_errors(parse_phased_definition(definition))

    assert "needs a source read or the team trends" in error["message"]
