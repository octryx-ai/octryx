from __future__ import annotations

import pytest

from app.models import WorkflowRun
from app.services.workflow_runs.actions import available_actions
from app.services.workflow_runs.records import main_session_id
from tests.flow_post_support import FLOWS, bound_target, flow_body, person, teams_bot  # noqa: F401 - fixture
from tests.flow_support import gateway_model, tickets  # noqa: F401 - fixtures


async def _waiting(client, db, headers, body) -> tuple[dict, WorkflowRun]:
    flow = (await client.post(FLOWS, json=body, headers=headers)).json()["flow"]
    ran = await client.post(f"{FLOWS}/{flow['id']}/run", headers=headers)
    assert ran.status_code == 200, ran.text
    run = await db.get(WorkflowRun, ran.json()["run_id"])
    assert (run.current_node_id, run.status) == ("approve", "waiting")
    return flow, run


@pytest.mark.asyncio
async def test_a_flows_approval_says_approve_and_post_and_offers_no_place_to_run(
    client, db, tickets, gateway_model, teams_bot,  # noqa: F811
):
    user, headers, workspace_id = await person(client, db, "member")
    target = await bound_target(db, workspace_id, user.id)
    _flow, run = await _waiting(client, db, headers, flow_body(workspace_id, post={"target": target}))
    actions = await available_actions(db, run, access="write", user=user)
    keys = {action["key"]: action["label"] for action in actions}
    assert keys["confirm"] == "Approve and post"
    assert "change_runtime" not in keys  # every step runs on the platform: there is no runner to choose
    assert run.node_state["waiting"]["payload"]["posts"] is True


@pytest.mark.asyncio
async def test_a_brief_nobody_posts_is_approved_and_the_flow_row_links_to_its_run(
    client, db, tickets, gateway_model,  # noqa: F811
):
    user, headers, workspace_id = await person(client, db, "member")
    flow, run = await _waiting(client, db, headers, flow_body(workspace_id))
    labels = [action["label"] for action in await available_actions(db, run, access="write", user=user)]
    assert "Approve" in labels and "Go to the next phase" not in labels
    listed = (await client.get(f"{FLOWS}?workspace_id={workspace_id}", headers=headers)).json()["flows"]
    [row] = [item for item in listed if item["id"] == flow["id"]]
    session_id = await main_session_id(db, run)
    assert session_id and row["runs"][0]["session_id"] == session_id


@pytest.mark.asyncio
async def test_not_using_a_brief_is_offered_only_where_it_ends_the_run(
    client, db, tickets, gateway_model,  # noqa: F811
):
    from app.models import FlowDefinitionVersion

    user, headers, workspace_id = await person(client, db, "member")
    _flow, run = await _waiting(client, db, headers, flow_body(workspace_id))
    labels = {action["key"]: action["label"] for action in await available_actions(db, run, access="write", user=user)}
    assert labels["change"] == "Do not use it"
    version = await db.get(FlowDefinitionVersion, run.flow_definition_version_id)
    version.definition_json = {**version.definition_json, "edges": [
        {**edge, "target_node_id": "compose"} if edge["source_node_id"] == "approve" and edge.get("when") == "changed"
        else edge for edge in version.definition_json["edges"]]}
    await db.flush()
    labels = {action["key"]: action["label"] for action in await available_actions(db, run, access="write", user=user)}
    assert labels["change"] == "Send it back"
