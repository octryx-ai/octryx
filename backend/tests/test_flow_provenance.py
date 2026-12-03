from __future__ import annotations

import pytest

from app.models import WorkflowRun
from app.services.workflow_runs.actions import perform_action
from tests.devices.device_support import member_with_headers
from tests.flow_post_support import FLOWS, bound_target, flow_body, person, teams_bot  # noqa: F401 - fixture
from tests.flow_support import SOURCE, gateway_model, tickets  # noqa: F401 - fixtures


@pytest.mark.asyncio
async def test_the_provenance_names_sources_model_items_approver_and_post_and_holds_no_item_text(
    client, db, tickets, gateway_model, teams_bot,  # noqa: F811
):
    user, headers, workspace_id = await person(client, db, "member")
    target = await bound_target(db, workspace_id, user.id)
    flow = (await client.post(FLOWS, json=flow_body(workspace_id, post={"target": target}), headers=headers)).json()[
        "flow"]
    ran = await client.post(f"{FLOWS}/{flow['id']}/run", headers=headers)
    run = await db.get(WorkflowRun, ran.json()["run_id"])
    path = f"{FLOWS}/{flow['id']}/runs/{run.id}"
    assert (await client.get(f"{path}/brief", headers=headers)).json()["approval"] is None
    from app.models import WorkflowRunDecision

    # A "confirmed" on a step that does not show the brief is no approval of it.
    db.add(WorkflowRunDecision(run_id=run.id, node_id="yesterday", kind="confirmation", subject="advance",
                               action="confirmed", payload={}, decided_by=user.id))
    await db.flush()
    assert (await client.get(f"{path}/brief", headers=headers)).json()["approval"] is None
    await perform_action(db, run, user=user, body={"action": "confirm",
                                                   "payload_hash": run.node_state["waiting"]["payload_hash"]})

    answer = await client.get(f"{path}/provenance", headers=headers)
    assert answer.status_code == 200, answer.text
    provenance = answer.json()
    assert provenance["entity"] == {"kind": "brief", "run_id": run.id, "workflow": run.workflow_key,
                                    "workspace_id": workspace_id, "created_at": provenance["entity"]["created_at"]}
    assert [activity["kind"] for activity in provenance["activities"]] == ["gather", "compose", "post"]
    gather, compose, post = provenance["activities"]
    assert (gather["source"], gather["items"]) == (SOURCE, ["OPS-1", "OPS-2"])
    assert compose["cited"] == ["OPS-1", "OPS-2"] and compose["model"]
    assert post["target_id"] == target
    assert provenance["used"] == ["OPS-1", "OPS-2"]
    assert provenance["agents"] == {"requester": user.id, "models": [compose["model"]], "sources": [SOURCE],
                                    "approver": user.id}
    assert provenance["approval"]["by"] == user.id and provenance["approval"]["at"]
    assert "Login is slow" not in answer.text and "Acme" not in answer.text  # ids, never the items' text
    page = (await client.get(f"{path}/brief", headers=headers)).json()
    assert page["approval"]["by"] == user.id and page["approval"]["name"]


@pytest.mark.asyncio
async def test_someone_outside_the_workspace_gets_no_provenance(
    client, db, tickets, gateway_model,  # noqa: F811
):
    _user, headers, workspace_id = await person(client, db, "member")
    flow = (await client.post(FLOWS, json=flow_body(workspace_id), headers=headers)).json()["flow"]
    run_id = (await client.post(f"{FLOWS}/{flow['id']}/run", headers=headers)).json()["run_id"]
    _stranger, stranger_headers = await member_with_headers(client, db, "provenance-stranger")
    answer = await client.get(f"{FLOWS}/{flow['id']}/runs/{run_id}/provenance", headers=stranger_headers)
    assert answer.status_code == 404
