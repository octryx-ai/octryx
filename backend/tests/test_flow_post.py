from __future__ import annotations

import pytest
from sqlalchemy import select

from app.config import get_settings
from app.models import AuditLog, FlowDefinition, FlowDefinitionVersion, FlowPostTarget, Project, WorkflowRun
from app.services.workflow_runs.actions import perform_action
from tests.flow_post_support import FLOWS, bound_target, flow_body, person, teams_bot  # noqa: F401 - fixture
from tests.flow_support import BRIEF, gateway_model, tickets  # noqa: F401 - fixtures


async def _confirmed(db, user, flow: dict, headers: dict, client) -> WorkflowRun:
    ran = await client.post(f"{FLOWS}/{flow['id']}/run", headers=headers)
    assert ran.status_code == 200, ran.text
    run = await db.get(WorkflowRun, ran.json()["run_id"])
    assert (run.current_node_id, run.status) == ("approve", "waiting")
    await perform_action(db, run, user=user, body={"action": "confirm",
                                                   "payload_hash": run.node_state["waiting"]["payload_hash"]})
    return run


@pytest.mark.asyncio
async def test_a_member_posts_the_approved_brief_to_the_channel_they_bound_and_publishes_that_flow_alone(
    client, db, tickets, gateway_model, teams_bot, monkeypatch,  # noqa: F811
):
    monkeypatch.setattr(get_settings(), "platform_public_origin", "https://octryx.example.test")
    user, headers, workspace_id = await person(client, db, "member")
    target = await bound_target(db, workspace_id, user.id)
    created = await client.post(FLOWS, json=flow_body(workspace_id, post={"target": target}), headers=headers)
    assert created.status_code == 201, created.text
    flow = created.json()["flow"]
    version = (await db.execute(select(FlowDefinitionVersion).join(FlowDefinition).where(
        FlowDefinition.key == flow["workflow_key"]))).scalar_one()
    assert (version.status, version.published_by) == ("published", user.id)
    assert version.publish_metadata["four_eyes_status"] == "not_required_self_publishable_flow"
    assert teams_bot.sent == []  # nothing goes out before the person lets the brief on
    run = await _confirmed(db, user, flow, headers, client)
    assert (run.status, run.outcome) == ("completed", "done")
    [(reference, text)] = teams_bot.sent
    assert reference.startswith("thread|https://smba.example.test/") and BRIEF in text
    assert f"https://octryx.example.test/chat?area=work&work_view=flows&flow_id={flow['id']}&run_id={run.id}" in text
    assert run.context["posted"]["post"]["target_id"] == target
    audit = (await db.execute(select(AuditLog).where(AuditLog.action == "flow_brief_posted"))).scalar_one()
    assert (audit.resource_id, audit.project_id, audit.details["target_id"]) == (run.id, workspace_id, target)
    page = await client.get(f"{FLOWS}/{flow['id']}/runs/{run.id}/brief", headers=headers)
    assert page.status_code == 200, page.text
    body = page.json()
    assert body["brief"]["text"] == BRIEF and [item["id"] for item in body["items"]] == ["OPS-1", "OPS-2"]
    assert "raw" not in body["items"][0] and body["items"][1]["customer"] == "Acme"
    assert [entry["target_id"] for entry in body["posted"]] == [target]


@pytest.mark.asyncio
async def test_a_post_to_someone_elses_channel_keeps_four_eyes_and_an_unknown_target_is_refused(
    client, db, tickets,  # noqa: F811
):
    owner, _owner_headers, workspace_id = await person(client, db, "member")
    _author, headers, _ = await person(client, db, "member")
    theirs = await bound_target(db, workspace_id, owner.id)
    refused = await client.post(FLOWS, json=flow_body(workspace_id, post={"target": theirs}), headers=headers)
    assert refused.status_code == 409, refused.text
    unknown = await client.post(FLOWS, json=flow_body(workspace_id, post={"target": "no-such-target"}),
                                headers=headers)
    assert unknown.status_code == 422 and unknown.json()["detail"]["code"] == "post_target_unknown"


@pytest.mark.asyncio
async def test_a_workspace_classified_above_the_targets_ceiling_never_posts_until_an_admin_raises_it(
    client, db, tickets,  # noqa: F811
):
    user, headers, workspace_id = await person(client, db, "member")
    _admin, admin_headers, _ = await person(client, db, "admin")
    project = await db.get(Project, workspace_id)
    project.config = {**dict(project.config), "data_policy": {"classification": "confidential"}}
    target = await bound_target(db, workspace_id, user.id)
    above = await client.post(FLOWS, json=flow_body(workspace_id, post={"target": target}), headers=headers)
    assert above.status_code == 422 and above.json()["detail"]["code"] == "post_target_above_ceiling"
    path = f"{FLOWS}/post-targets/{target}"
    member = await client.patch(path, json={"classification_ceiling": "confidential"}, headers=headers)
    assert member.status_code == 403
    raised = await client.patch(path, json={"classification_ceiling": "confidential"}, headers=admin_headers)
    assert raised.status_code == 200 and raised.json()["target"]["classification_ceiling"] == "confidential"
    made = await client.post(FLOWS, json=flow_body(workspace_id, post={"target": target}), headers=headers)
    assert made.status_code == 201, made.text


@pytest.mark.asyncio
async def test_a_removed_target_stops_the_post_visibly_and_only_its_binder_or_an_admin_removes_it(
    client, db, tickets, gateway_model, teams_bot,  # noqa: F811
):
    user, headers, workspace_id = await person(client, db, "member")
    _other, other_headers, _ = await person(client, db, "member")
    target = await bound_target(db, workspace_id, user.id)
    flow = (await client.post(FLOWS, json=flow_body(workspace_id, post={"target": target}),
                              headers=headers)).json()["flow"]
    listed = (await client.get(f"{FLOWS}/post-targets", params={"workspace_id": workspace_id},
                               headers=other_headers)).json()["targets"]
    assert [(item["id"], item["own"], item["may_remove"]) for item in listed] == [(target, False, False)]
    assert (await client.delete(f"{FLOWS}/post-targets/{target}", headers=other_headers)).status_code == 403
    assert (await client.delete(f"{FLOWS}/post-targets/{target}", headers=headers)).status_code == 200
    assert (await db.get(FlowPostTarget, target)).deleted_at is not None
    run = await _confirmed(db, user, flow, headers, client)
    assert (run.current_node_id, teams_bot.sent) == ("stopped", [])


@pytest.mark.asyncio
async def test_a_brief_page_answers_only_for_a_run_of_that_flow_to_a_member_of_its_workspace(
    client, db, tickets, gateway_model,  # noqa: F811
):
    _user, headers, workspace_id = await person(client, db, "member")
    first = (await client.post(FLOWS, json=flow_body(workspace_id), headers=headers)).json()["flow"]
    second = (await client.post(FLOWS, json=flow_body(workspace_id), headers=headers)).json()["flow"]
    run_id = (await client.post(f"{FLOWS}/{first['id']}/run", headers=headers)).json()["run_id"]
    assert (await client.get(f"{FLOWS}/{first['id']}/runs/{run_id}/brief", headers=headers)).status_code == 200
    other_flow = await client.get(f"{FLOWS}/{second['id']}/runs/{run_id}/brief", headers=headers)
    assert other_flow.status_code == 404 and other_flow.json()["detail"]["code"] == "flow_not_found"
    from tests.devices.device_support import member_with_headers

    _stranger, stranger_headers = await member_with_headers(client, db, "post-stranger")
    stranger = await client.get(f"{FLOWS}/{first['id']}/runs/{run_id}/brief", headers=stranger_headers)
    assert stranger.status_code == 404 and stranger.json()["detail"] == other_flow.json()["detail"]


@pytest.mark.asyncio
async def test_external_items_from_an_internal_source_stop_a_post_nobody_let_on(
    client, db, gateway_model, teams_bot,  # noqa: F811
):
    from app.services.workflow_runs.sources.contract import register_source, unregister_source
    from tests.flow_support import SOURCE, TICKETS

    async def desk_items(_db, _request):
        # A team board that hands on one service-desk item: the source is internal, the item is not.
        return {"items": [TICKETS[0], {**TICKETS[1], "external": True}], "next_cursor": None}

    register_source(SOURCE, desk_items)
    try:
        user, headers, workspace_id = await person(client, db, "member")
        target = await bound_target(db, workspace_id, user.id)
        created = await client.post(FLOWS, json=flow_body(workspace_id, approval=False, post={"target": target}),
                                    headers=headers)
        assert created.status_code == 201, created.text  # nothing external is known when the flow is made
        ran = await client.post(f"{FLOWS}/{created.json()['flow']['id']}/run", headers=headers)
        run = await db.get(WorkflowRun, ran.json()["run_id"])
    finally:
        unregister_source(SOURCE)
    assert run.context["gathered"]["yesterday"]["external"] is True
    assert (run.current_node_id, teams_bot.sent) == ("stopped", [])


@pytest.mark.asyncio
async def test_the_editor_publishes_a_post_to_the_authors_own_channel_alone_and_a_teammates_for_review(
    client, db, tickets,  # noqa: F811
):
    from tests.flow_support import SOURCE

    owner, _owner_headers, workspace_id = await person(client, db, "member")
    user, headers, _ = await person(client, db, "member")
    mine, theirs = await bound_target(db, workspace_id, user.id), await bound_target(db, workspace_id, owner.id, "ops")
    line = [{"kind": "gather", "source": SOURCE, "title": "Yesterday", "query": {}},
            {"kind": "compose", "instruction": "Write what changed."}, {"kind": "post", "target": mine}]
    created = await client.post(FLOWS, json={"workspace_id": workspace_id, "name": "Team daily", "blocks": line},
                                headers=headers)
    assert created.status_code == 201, created.text
    flow_id = created.json()["flow"]["id"]
    editor = (await client.get(f"{FLOWS}/{flow_id}/editor", headers=headers)).json()
    assert editor["blocks"][-1] == {"id": "post_1", "kind": "post", "target": mine}
    line[-1] = {"kind": "post", "target": theirs}
    await client.put(f"{FLOWS}/{flow_id}/draft", json={"blocks": line}, headers=headers)
    waiting = (await client.post(f"{FLOWS}/{flow_id}/publish", headers=headers)).json()
    assert waiting["state"] == "awaiting_review"


@pytest.mark.asyncio
async def test_removing_the_teams_channel_config_releases_its_places_and_every_change_is_audited(client, db):
    from app.models import ChannelConfig
    from app.services.channel_config.service import ChannelConfigService

    user, headers, workspace_id = await person(client, db, "member")
    _admin, admin_headers, _ = await person(client, db, "admin")
    target_id = await bound_target(db, workspace_id, user.id)
    config_id = (await db.get(FlowPostTarget, target_id)).channel_config_id
    assert (await client.patch(f"{FLOWS}/post-targets/{target_id}", json={"classification_ceiling": "confidential"},
                               headers=admin_headers)).status_code == 200
    assert await ChannelConfigService.delete(db, config_id) is True  # no foreign key left behind
    target = await db.get(FlowPostTarget, target_id)
    assert (target.channel_config_id, target.deleted_at is not None) == (None, True)
    assert await db.get(ChannelConfig, config_id) is None
    actions = (await db.execute(select(AuditLog.action).where(AuditLog.resource_id == target_id))).scalars().all()
    assert sorted(actions) == ["flow_post_target.bound", "flow_post_target.ceiling_changed"]


@pytest.mark.asyncio
async def test_a_bot_switched_off_or_moved_since_binding_never_posts(
    client, db, tickets, gateway_model, teams_bot,  # noqa: F811
):
    from app.models import ChannelConfig

    user, headers, workspace_id = await person(client, db, "member")
    target_id = await bound_target(db, workspace_id, user.id)
    flow = (await client.post(FLOWS, json=flow_body(workspace_id, post={"target": target_id}),
                              headers=headers)).json()["flow"]
    (await db.get(ChannelConfig, (await db.get(FlowPostTarget, target_id)).channel_config_id)).enabled = False
    run = await _confirmed(db, user, flow, headers, client)
    assert (run.current_node_id, teams_bot.sent) == ("stopped", [])
    assert "off or no longer this Workspace's" in run.context["actions"]["post"]["reason"]


@pytest.mark.asyncio
async def test_an_unclassified_workspace_is_told_so_and_another_workspaces_run_is_no_brief_of_this_flow(
    client, db, tickets, gateway_model,  # noqa: F811
):
    user, headers, workspace_id = await person(client, db, "member")
    project = await db.get(Project, workspace_id)
    target = await bound_target(db, workspace_id, user.id)
    project.config = {key: value for key, value in dict(project.config).items() if key != "data_policy"}
    refused = await client.post(FLOWS, json=flow_body(workspace_id, post={"target": target}), headers=headers)
    assert refused.json()["detail"]["code"] == "workspace_classification_missing"
    mine = (await client.post(FLOWS, json=flow_body(workspace_id), headers=headers)).json()["flow"]
    from app.models import WorkflowRun as Run

    foreign = Run(project_id=(await db.execute(select(Project.id).where(Project.id != workspace_id))).scalars().first(),
                  workflow_kind="phased", workflow_key=mine["workflow_key"], status="completed", requested_by=user.id)
    db.add(foreign)
    await db.flush()
    answer = await client.get(f"{FLOWS}/{mine['id']}/runs/{foreign.id}/brief", headers=headers)
    unknown = await client.get(f"{FLOWS}/{mine['id']}/runs/no-such-run/brief", headers=headers)
    assert answer.status_code == unknown.status_code == 404 and answer.json()["detail"] == unknown.json()["detail"]


@pytest.mark.asyncio
async def test_a_post_names_who_answers_for_the_run_and_is_refused_when_nobody_does(
    client, db, tickets, gateway_model, teams_bot,  # noqa: F811
):
    from sqlalchemy import delete, update

    from app.models import ProjectUserRoleAssignment, Role, User, UserProject, UserRole
    from app.services.webhook_service_user import ACCOUNT_TYPE_WEBHOOK_SERVICE

    user, headers, workspace_id = await person(client, db, "member")
    target = await bound_target(db, workspace_id, user.id)
    flow = (await client.post(FLOWS, json=flow_body(workspace_id, approval=False, post={"target": target}),
                              headers=headers)).json()["flow"]
    user.account_type = ACCOUNT_TYPE_WEBHOOK_SERVICE  # a run no person requested: the Workspace's admin answers
    # Such an account is the viewer of its one Workspace; without that binding it may not publish.
    await db.execute(delete(UserRole).where(UserRole.user_id == user.id))
    await db.execute(update(UserProject).where(UserProject.user_id == user.id).values(role="viewer"))
    viewer = (await db.execute(select(Role.id).where(Role.name == "viewer"))).scalar_one()
    db.add_all([UserRole(user_id=user.id, role_id=viewer),
                ProjectUserRoleAssignment(user_id=user.id, project_id=workspace_id, role_name="viewer")])
    await db.flush()
    first = await client.post(f"{FLOWS}/{flow['id']}/run", headers=headers)
    assert first.status_code == 200, first.text
    [(_reference, text)] = teams_bot.sent
    assert "Written by an agent (octryx) — responsible: " in text
    await db.execute(update(User).where(User.id != user.id).values(is_active=False))
    second = await client.post(f"{FLOWS}/{flow['id']}/run", headers=headers)
    run = await db.get(WorkflowRun, second.json()["run_id"])
    assert (run.current_node_id, len(teams_bot.sent)) == ("stopped", 1)
    assert "Nobody answers for this run" in run.context["actions"]["post"]["reason"]
