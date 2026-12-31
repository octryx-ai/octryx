from __future__ import annotations

from types import SimpleNamespace

import pytest
from sqlalchemy import select

from app.models import FlowPostTarget
from app.services.channel_router_runtime.post_here import bind_here, is_post_here
from app.services.flows.templates import template_definition
from app.services.workflow_runs.graph_validation import validate_phased_definition
from app.services.workflow_runs.self_publish import self_publishable
from app.services.workflow_runs.sources.contract import register_source, unregister_source
from tests.flow_post_support import FLOWS, person, teams_channel
from tests.flow_support import SOURCE, tickets  # noqa: F401 - fixture

DESK = "customer_desk"


@pytest.fixture
def customer_desk():
    async def adapter(_db, _request):
        return {"items": []}

    register_source(DESK, adapter, external=True)
    yield DESK
    unregister_source(DESK)


def _flow(*, approve: bool, source: str = DESK, let_on: str = "confirmed") -> dict:
    nodes = [{"id": "start", "type": "start"},
             {"id": "desk", "type": "platform_action", "config": {"action": "source.list",
                                                                  "params": {"source": source}}},
             {"id": "compose", "type": "platform_action", "config": {"action": "compose.brief",
                                                                     "params": {"instruction": "Brief."}}},
             {"id": "post", "type": "platform_action", "config": {"action": "channel.post",
                                                                  "params": {"target": "target-1"}}},
             {"id": "done", "type": "outcome", "config": {"outcome": "done"}},
             {"id": "stopped", "type": "outcome", "config": {"outcome": "blocked"}}]
    edges = [{"id": "e0", "source_node_id": "start", "target_node_id": "desk"},
             {"id": "e1", "source_node_id": "desk", "target_node_id": "compose", "when": "succeeded"},
             {"id": "e1f", "source_node_id": "desk", "target_node_id": "stopped", "when": "failed"},
             {"id": "e3", "source_node_id": "post", "target_node_id": "done", "when": "succeeded"},
             {"id": "e3f", "source_node_id": "post", "target_node_id": "stopped", "when": "failed"},
             {"id": "e2f", "source_node_id": "compose", "target_node_id": "stopped", "when": "failed"}]
    if not approve:
        return {"execution_kind": "phased", "nodes": nodes,
                "edges": [*edges, {"id": "e2", "source_node_id": "compose", "target_node_id": "post",
                                   "when": "succeeded"}]}
    nodes.append({"id": "approve", "type": "user_confirmation",
                  "config": {"subject": "advance", "shows": "composed_brief"}})
    routes = {"confirmed": "stopped", "changed": "stopped", "stopped": "stopped"} | {let_on: "post"}
    return {"execution_kind": "phased", "nodes": nodes, "edges": [
        *edges, {"id": "e2", "source_node_id": "compose", "target_node_id": "approve", "when": "succeeded"},
        *({"id": f"ea_{when}", "source_node_id": "approve", "target_node_id": target, "when": when}
          for when, target in routes.items())]}


def _codes(definition: dict) -> list[str]:
    return [error["code"] for error in validate_phased_definition(definition)["errors"]]


def test_customer_content_reaches_a_post_only_through_a_person_who_let_the_brief_on(customer_desk):
    assert "flow_post_needs_approval" in _codes(_flow(approve=False))
    assert "flow_post_needs_approval" not in _codes(_flow(approve=True))
    # A "stopped" answer that still leads to the post lets nothing on.
    assert "flow_post_needs_approval" in _codes(_flow(approve=True, let_on="stopped"))
    # An unknown source counts as outside the company.
    assert "flow_post_needs_approval" in _codes(_flow(approve=False, source="never-registered"))


def test_internal_team_items_may_post_without_an_approval(tickets):  # noqa: F811
    assert "flow_post_needs_approval" not in _codes(_flow(approve=False, source=SOURCE))


def test_the_template_refuses_a_post_of_customer_content_without_approval_instead_of_adding_one(customer_desk):
    from fastapi import HTTPException

    params = {"sources": [{"step": "desk", "source": DESK}], "approval": False, "post": {"target": "target-1"}}
    with pytest.raises(HTTPException) as refused:
        template_definition("daily_brief", params)
    assert refused.value.detail["code"] == "flow_post_needs_approval"
    with_approval = template_definition("daily_brief", {**params, "approval": True})
    assert "flow_post_needs_approval" not in _codes(with_approval)


def test_a_post_is_the_authors_own_to_publish_only_to_a_place_they_bound(tickets):  # noqa: F811
    definition = template_definition("daily_brief", {"sources": [{"step": "yesterday", "source": SOURCE}],
                                                     "post": {"target": "target-1"}})
    assert self_publishable(definition, own_targets=frozenset({"target-1"}))
    assert not self_publishable(definition, own_targets=frozenset({"target-2"}))
    assert not self_publishable(definition)


def _teams_message(channel_type: str = "channel", **channel_data) -> dict:
    data = {"tenant": {"id": "tenant-1"}, "team": {"id": "team-1", "name": "Shop team"},
            "channel": {"id": "19:daily@thread.tacv2", "name": "daily"}} | channel_data
    return {"channel_type": channel_type, "raw": {"serviceUrl": "https://smba.example.test/emea/",
                                                  "channelData": data}}


@pytest.mark.asyncio
async def test_post_briefs_here_binds_the_channel_to_its_sender_and_refuses_viewers_and_direct_chats(client, db):
    assert is_post_here("Post briefs here.") and not is_post_here("post the briefs somewhere")
    member, _headers, workspace_id = await person(client, db, "member")
    viewer, _viewer_headers, _ = await person(client, db, "viewer")
    teammate, _teammate_headers, _ = await person(client, db, "member")
    config = await teams_channel(db, workspace_id)
    bot = SimpleNamespace(plugin_id="msteams")

    async def bind(message: dict, sender: str | None) -> str:
        return await bind_here(db, plugin=bot, msg=message, channel_id=str(config.id), project_id=workspace_id,
                               sender_user_id=sender)

    assert "Viewers" in await bind(_teams_message(), viewer.id)
    assert "channel" in await bind(_teams_message("personal"), member.id)
    assert "not linked" in await bind(_teams_message(), None)
    assert "not linked" in await bind(_teams_message(), "no-such-user")
    member.is_active = False
    assert "switched off" in await bind(_teams_message(), member.id)
    member.is_active = True
    assert "daily now takes briefs" in await bind(_teams_message(), member.id)
    assert "already takes briefs" in await bind(_teams_message(), teammate.id)  # the first binder keeps it
    [target] = (await db.execute(select(FlowPostTarget).where(FlowPostTarget.project_id == workspace_id))).scalars()
    assert (target.owner_user_id, target.channel_config_id, target.classification_ceiling) == (
        member.id, config.id, "internal")
    assert target.reference == "thread|https://smba.example.test/emea/|tenant-1|team-1|19:daily@thread.tacv2"


@pytest.mark.asyncio
async def test_the_places_to_post_are_listed_to_members_of_the_workspace_only(client, db):
    from tests.devices.device_support import member_with_headers

    _user, headers, workspace_id = await person(client, db, "member")
    listed = await client.get(f"{FLOWS}/post-targets", params={"workspace_id": workspace_id}, headers=headers)
    assert listed.json() == {"targets": []}
    _stranger, stranger_headers = await member_with_headers(client, db, "post-rules-stranger")
    refused = await client.get(f"{FLOWS}/post-targets", params={"workspace_id": workspace_id},
                               headers=stranger_headers)
    assert refused.status_code == 404


def test_only_a_confirmation_that_shows_the_brief_after_its_compose_lets_customer_content_on(customer_desk):
    blind = _flow(approve=True)
    approve = next(node for node in blind["nodes"] if node["id"] == "approve")
    approve["config"] = {"subject": "advance"}  # asks, but shows nothing
    assert "flow_post_needs_approval" in _codes(blind)
    early = _flow(approve=True)
    # The confirmation shows a brief, but sits before the Compose the Post sends.
    for edge in early["edges"]:
        if edge["source_node_id"] == "desk" and edge["when"] == "succeeded":
            edge["target_node_id"] = "approve"
        elif edge["source_node_id"] == "compose" and edge["when"] == "succeeded":
            edge["target_node_id"] = "post"
        elif edge["source_node_id"] == "approve" and edge["when"] == "confirmed":
            edge["target_node_id"] = "compose"
    assert "flow_post_needs_approval" in _codes(early)


def test_the_post_and_the_binding_name_the_teams_plugin_the_platform_registers():
    from app.plugins import plugin_manager
    from app.plugins.channels.teams_plugin import TeamsPlugin
    from app.plugins.channels.teams_plugin_info import TEAMS_PLUGIN_ID

    # The Post and "post briefs here" check a channel's plugin_id; it must be the id the real bot is loaded with.
    assert plugin_manager._plugin_classes.get(TEAMS_PLUGIN_ID) is TeamsPlugin
