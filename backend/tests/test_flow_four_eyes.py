from __future__ import annotations

import uuid

import pytest
from sqlalchemy import select

from app.models import FlowDefinition, FlowDefinitionVersion, Project, UserProject
from app.services.flows.blocks import BlockField, BlockSpec, register_block, unregister_block
from tests.devices.device_support import member_with_headers
from tests.flow_support import SOURCE, tickets  # noqa: F401 - fixture
from tests.test_flows_api import FLOWS, _body, _person

GATHER = {"kind": "gather", "source": SOURCE, "title": "Yesterday", "query": {"since": "-24h"}}
COMPOSE = {"kind": "compose", "instruction": "Write what changed."}
WRITING = [GATHER, COMPOSE, {"kind": "comment", "text_from": "findings"}]
VERSIONS = "/api/v1/flows/versions"


@pytest.fixture
def comment_block():
    register_block(BlockSpec("comment", "Comment on the ticket", (BlockField("text_from", "Text", "text"),),
                             lambda values: {"type": "platform_action", "label": "Comment",
                                             "config": {"action": "jira.comment",
                                                        "params": {"text_from": values["text_from"]}}}))
    yield
    unregister_block("comment")


async def _draft(db, flow) -> FlowDefinitionVersion:
    draft = (await db.execute(select(FlowDefinitionVersion).join(FlowDefinition).where(
        FlowDefinition.key == flow["workflow_key"], FlowDefinitionVersion.status == "draft"))).scalar_one()
    await db.refresh(draft)
    return draft


@pytest.mark.asyncio
async def test_a_workspace_admin_other_than_the_author_publishes_a_writing_draft_from_the_editor(
    client, db, tickets, comment_block,  # noqa: F811
):
    author, headers, workspace_id = await _person(client, db, "member")
    _member, member_headers, _ = await _person(client, db, "member")
    _admin, admin_headers, _ = await _person(client, db, "admin")
    flow = (await client.post(FLOWS, json=_body(workspace_id), headers=headers)).json()["flow"]
    await client.put(f"{FLOWS}/{flow['id']}/draft", json={"blocks": WRITING}, headers=headers)
    assert (await client.post(f"{FLOWS}/{flow['id']}/publish", headers=headers)).json()["state"] == "awaiting_review"
    assert (await client.post(f"{FLOWS}/{flow['id']}/publish", headers=member_headers)).status_code == 403
    editor = (await client.get(f"{FLOWS}/{flow['id']}/editor", headers=admin_headers)).json()
    # The editor saves before it publishes: the same line saved again keeps the author's proposal and its author.
    resaved = await client.put(f"{FLOWS}/{flow['id']}/draft", json={"blocks": editor["draft"]}, headers=admin_headers)
    assert resaved.status_code == 200, resaved.text
    assert ((await _draft(db, flow)).created_by, resaved.json()["review"]) == (author.id, "awaiting_approval")
    published = (await client.post(f"{FLOWS}/{flow['id']}/publish", headers=admin_headers)).json()
    assert (published["state"], published["draft"], [block["kind"] for block in published["blocks"]]) == (
        "published", None, ["gather", "compose", "comment"])


@pytest.mark.asyncio
async def test_the_version_routes_admit_the_flows_workspace_admins_and_no_other_member(
    client, db, tickets, comment_block,  # noqa: F811
):
    _author, headers, workspace_id = await _person(client, db, "member")
    _admin, admin_headers, _ = await _person(client, db, "admin")
    flow = (await client.post(FLOWS, json=_body(workspace_id), headers=headers)).json()["flow"]
    await client.put(f"{FLOWS}/{flow['id']}/draft", json={"blocks": WRITING}, headers=headers)
    draft = await _draft(db, flow)
    for path in ("request-review", "publish"):
        refused = await client.post(f"{VERSIONS}/{draft.id}/{path}", headers=headers)
        assert refused.status_code == 403, path
    published = await client.post(f"{VERSIONS}/{draft.id}/publish", headers=admin_headers)
    assert published.status_code == 200, published.text
    assert (await _draft_status(db, draft.id)) == "published"


async def _draft_status(db, version_id: str) -> str:
    query = select(FlowDefinitionVersion.status).where(FlowDefinitionVersion.id == version_id)
    return await db.scalar(query.execution_options(populate_existing=True))


@pytest.mark.asyncio
async def test_a_workflow_that_is_not_a_line_of_blocks_stays_the_installation_admins(client, db, tickets):  # noqa: F811
    _author, headers, workspace_id = await _person(client, db, "member")
    _admin, admin_headers, _ = await _person(client, db, "admin")
    flow = (await client.post(FLOWS, json=_body(workspace_id), headers=headers)).json()["flow"]
    await client.put(f"{FLOWS}/{flow['id']}/draft", json={"blocks": [GATHER, COMPOSE]}, headers=headers)
    draft = await _draft(db, flow)
    draft.definition_json = {**draft.definition_json, "blocks": [],
                             "nodes": [*draft.definition_json["nodes"][:-1], {"id": "stopped", "type": "outcome",
                                                                              "label": "Halt", "config": {}}]}
    await db.commit()
    assert (await client.post(f"{VERSIONS}/{draft.id}/publish", headers=admin_headers)).status_code == 403


@pytest.mark.asyncio
@pytest.mark.parametrize("beside", ["definition", "runtime_settings", "policy_bindings"])
async def test_a_line_of_blocks_with_anything_beside_it_stays_the_installation_admins(
    client, db, tickets, beside,  # noqa: F811
):
    _author, headers, workspace_id = await _person(client, db, "member")
    _admin, admin_headers, _ = await _person(client, db, "admin")
    flow = (await client.post(FLOWS, json=_body(workspace_id), headers=headers)).json()["flow"]
    await client.put(f"{FLOWS}/{flow['id']}/draft", json={"blocks": [GATHER, COMPOSE]}, headers=headers)
    draft = await _draft(db, flow)
    if beside == "definition":
        draft.definition_json = {**draft.definition_json, "budget": {"max_cost_usd": 500}}
    else:
        setattr(draft, beside, {"set_elsewhere": True})
    await db.commit()
    assert (await client.post(f"{VERSIONS}/{draft.id}/publish", headers=admin_headers)).status_code == 403


@pytest.mark.asyncio
async def test_an_admin_of_another_workspace_and_a_workspace_admin_author_never_publish_through_the_routes(
    client, db, tickets, comment_block,  # noqa: F811
):
    author, headers, workspace_id = await _person(client, db, "admin")
    other = Project(id=str(uuid.uuid4()), name=f"other-{uuid.uuid4().hex[:6]}", is_active=True, config={})
    stranger, stranger_headers = await member_with_headers(client, db, f"flow-other-{uuid.uuid4().hex[:6]}")
    db.add_all([other, UserProject(user_id=stranger.id, project_id=other.id, role="admin")])
    await db.commit()
    flow = (await client.post(FLOWS, json=_body(workspace_id), headers=headers)).json()["flow"]
    await client.put(f"{FLOWS}/{flow['id']}/draft", json={"blocks": WRITING}, headers=headers)
    draft = await _draft(db, flow)
    for path in ("request-review", "publish"):
        assert (await client.post(f"{VERSIONS}/{draft.id}/{path}", headers=stranger_headers)).status_code == 403, path
    requested = await client.post(f"{VERSIONS}/{draft.id}/request-review", headers=headers)
    assert requested.status_code == 200, requested.text
    # Its own author is never the second person, even as a Workspace admin and wherever self-approval is allowed.
    own = await client.post(f"{VERSIONS}/{draft.id}/publish", headers=headers)
    assert (own.status_code, await _draft_status(db, draft.id), author.id) == (403, "draft", draft.created_by)


@pytest.mark.asyncio
async def test_a_workspace_admin_publishes_without_setting_the_versions_metadata(
    client, db, tickets, comment_block,  # noqa: F811
):
    _author, headers, workspace_id = await _person(client, db, "member")
    _admin, admin_headers, _ = await _person(client, db, "admin")
    flow = (await client.post(FLOWS, json=_body(workspace_id), headers=headers)).json()["flow"]
    await client.put(f"{FLOWS}/{flow['id']}/draft", json={"blocks": WRITING}, headers=headers)
    draft = await _draft(db, flow)
    published = await client.post(f"{VERSIONS}/{draft.id}/publish", json={"publish_metadata": {"test_fixture": True}},
                                  headers=admin_headers)
    assert published.status_code == 200, published.text
    await db.refresh(draft)
    assert "test_fixture" not in dict(draft.publish_metadata or {})
