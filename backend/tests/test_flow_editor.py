from __future__ import annotations

import pytest
from fastapi import HTTPException
from sqlalchemy import select

from app.models import FlowDefinition, FlowDefinitionVersion
from app.services.flows.blocks import BlockField, BlockSpec, blocks_of, compile_blocks, register_block, unregister_block
from app.services.flows.templates import template_definition
from tests.flow_support import SOURCE, gateway_model, tickets  # noqa: F401 - fixtures
from tests.phased_workflow_fixtures import reviewer_user
from tests.test_flows_api import FLOWS, _body, _person

GATHER = {"kind": "gather", "source": SOURCE, "title": "Yesterday", "query": {"since": "-24h"}}
COMPOSE = {"kind": "compose", "instruction": "Write what changed."}
APPROVAL = {"kind": "approval", "question": "Send it?"}


def _refused(blocks) -> str:
    with pytest.raises(HTTPException) as refused:
        compile_blocks(blocks)
    return refused.value.detail["message"]


def test_a_line_of_blocks_compiles_to_one_straight_workflow_and_reads_back(tickets):  # noqa: F811
    definition = compile_blocks([GATHER, COMPOSE, APPROVAL])
    assert [node["id"] for node in definition["nodes"]] == ["start", "gather_1", "compose_1", "approval_1", "done",
                                                             "stopped"]
    assert {(edge["source_node_id"], edge.get("when"), edge["target_node_id"]) for edge in definition["edges"]} == {
        ("start", None, "gather_1"), ("gather_1", "succeeded", "compose_1"), ("gather_1", "failed", "stopped"),
        ("compose_1", "succeeded", "approval_1"), ("compose_1", "failed", "stopped"),
        ("approval_1", "confirmed", "done"), ("approval_1", "changed", "stopped"), ("approval_1", "stopped", "stopped")}
    assert blocks_of(definition) == definition["blocks"]
    changed = {**definition, "nodes": [*definition["nodes"][:-1], {"id": "stopped", "type": "outcome",
                                                                   "label": "Halt", "config": {"outcome": "blocked"}}]}
    assert blocks_of(changed) is None  # edited outside the editor: it does not open there
    brief = template_definition("daily_brief", {"sources": [{"step": "yesterday", "source": SOURCE}]})
    assert [block["kind"] for block in blocks_of(brief)] == ["gather", "compose", "approval"]
    before_the_editor = {key: value for key, value in brief.items() if key != "blocks"}
    assert blocks_of(before_the_editor) == brief["blocks"]  # a flow made before the editor reads back from its nodes
    assert blocks_of({key: value for key, value in changed.items() if key != "blocks"}) is None


def test_a_line_that_cannot_run_is_refused_in_the_editors_words(tickets):  # noqa: F811
    assert "'Write a brief' needs 'Read from a source' or 'Team trends' before it." in _refused([COMPOSE])
    assert "at most 1 'Write a brief'" in _refused([GATHER, COMPOSE, COMPOSE])
    assert "not a kind of block" in _refused([{"kind": "shell"}])
    assert "fill in What to write" in _refused([GATHER, {"kind": "compose", "instruction": " "}])
    assert "no source named 'nowhere'" in _refused([{**GATHER, "source": "nowhere"}])
    assert "the query" in _refused([{**GATHER, "query": {"since": "yesterday"}}])
    assert "1 to 12 blocks" in _refused([GATHER] * 13)
    assert "its own id" in _refused([{**GATHER, "id": "done"}, COMPOSE])


@pytest.mark.asyncio
async def test_the_author_edits_a_draft_beside_the_running_version_and_publishes_a_read_only_one_alone(
    client, db, tickets,  # noqa: F811
):
    _author, headers, workspace_id = await _person(client, db, "member")
    kinds = (await client.get(f"{FLOWS}/blocks", headers=headers)).json()["kinds"]
    assert [kind["kind"] for kind in kinds] == ["gather", "compose", "approval", "who_does_what", "team_trends",
                                                    "post"]
    both = await client.post(FLOWS, json={**_body(workspace_id), "blocks": [GATHER, COMPOSE]}, headers=headers)
    assert (both.status_code, both.json()["detail"]["code"]) == (422, "flow_template_invalid")
    plain = {key: value for key, value in _body(workspace_id).items() if key not in ("template", "params")}
    created = await client.post(FLOWS, json={**plain, "blocks": [GATHER, COMPOSE, APPROVAL]}, headers=headers)
    flow = created.json()["flow"]
    assert created.status_code == 201 and flow["template"] is None
    editor = (await client.get(f"{FLOWS}/{flow['id']}/editor", headers=headers)).json()
    assert ([block["kind"] for block in editor["blocks"]], editor["draft"], editor["may_change"]) == (
        ["gather", "compose", "approval"], None, True)
    saved = (await client.put(f"{FLOWS}/{flow['id']}/draft", json={"blocks": [GATHER, COMPOSE]},
                              headers=headers)).json()
    assert [block["kind"] for block in saved["draft"]] == ["gather", "compose"]
    assert len(saved["blocks"]) == 3  # the running version is untouched until the draft is published
    published = (await client.post(f"{FLOWS}/{flow['id']}/publish", headers=headers)).json()
    assert (published["state"], [block["kind"] for block in published["blocks"]], published["draft"]) == (
        "published", ["gather", "compose"], None)
    refused = await client.put(f"{FLOWS}/{flow['id']}/draft", json={"blocks": [COMPOSE]}, headers=headers)
    assert (refused.status_code, refused.json()["detail"]["code"]) == (422, "flow_blocks_invalid")


@pytest.mark.asyncio
async def test_a_draft_with_a_step_that_writes_waits_for_a_second_admin_and_others_only_view(
    client, db, tickets,  # noqa: F811
):
    register_block(BlockSpec("comment", "Comment on the ticket", (BlockField("text_from", "Text", "text"),),
                             lambda values: {"type": "platform_action", "label": "Comment",
                                             "config": {"action": "jira.comment",
                                                        "params": {"text_from": values["text_from"]}}}))
    try:
        _author, headers, workspace_id = await _person(client, db, "member")
        _other, other_headers, _ = await _person(client, db, "member")
        flow = (await client.post(FLOWS, json=_body(workspace_id), headers=headers)).json()["flow"]
        assert (await client.get(f"{FLOWS}/{flow['id']}/editor", headers=other_headers)).json()["may_change"] is False
        assert (await client.put(f"{FLOWS}/{flow['id']}/draft", json={"blocks": [GATHER, COMPOSE]},
                                 headers=other_headers)).status_code == 403
        saved = await client.put(f"{FLOWS}/{flow['id']}/draft",
                                 json={"blocks": [GATHER, COMPOSE, {"kind": "comment", "text_from": "findings"}]},
                                 headers=headers)
        assert saved.status_code == 200, saved.text
        waiting = (await client.post(f"{FLOWS}/{flow['id']}/publish", headers=headers)).json()
        assert "state" in waiting, waiting
        assert (waiting["state"], waiting["review"], len(waiting["blocks"])) == ("awaiting_review",
                                                                                 "awaiting_approval", 3)
        draft = (await db.execute(select(FlowDefinitionVersion).join(FlowDefinition).where(
            FlowDefinition.key == flow["workflow_key"], FlowDefinitionVersion.status == "draft"))).scalar_one()
        from app.services.flow_definitions.publishing import publish_flow_definition_version

        await publish_flow_definition_version(db, version_id=draft.id, current_user=await reviewer_user(db))
        await db.commit()
        after = (await client.get(f"{FLOWS}/{flow['id']}/editor", headers=headers)).json()
        assert [block["kind"] for block in after["blocks"]] == ["gather", "compose", "comment"]
    finally:
        unregister_block("comment")


def _writing_line() -> list[dict]:
    return [GATHER, COMPOSE, {"kind": "comment", "text_from": "findings"}]


@pytest.mark.asyncio
async def test_a_writing_draft_another_person_saved_is_never_published_from_the_editor(client, db, tickets):  # noqa: F811
    register_block(BlockSpec("comment", "Comment on the ticket", (BlockField("text_from", "Text", "text"),),
                             lambda values: {"type": "platform_action", "label": "Comment",
                                             "config": {"action": "jira.comment",
                                                        "params": {"text_from": values["text_from"]}}}))
    try:
        _author, headers, workspace_id = await _person(client, db, "member")
        _admin, admin_headers, _ = await _person(client, db, "admin")
        flow = (await client.post(FLOWS, json=_body(workspace_id), headers=headers)).json()["flow"]
        saved = await client.put(f"{FLOWS}/{flow['id']}/draft", json={"blocks": _writing_line()}, headers=admin_headers)
        assert saved.status_code == 200, saved.text
        refused = await client.post(f"{FLOWS}/{flow['id']}/publish", headers=headers)
        assert (refused.status_code, refused.json()["detail"]["code"]) == (409, "flow_draft_needs_admin")
        draft = (await db.execute(select(FlowDefinitionVersion).join(FlowDefinition).where(
            FlowDefinition.key == flow["workflow_key"], FlowDefinitionVersion.status == "draft"))).scalar_one()
        await db.refresh(draft)
        assert draft.status == "draft" and "review" not in dict(draft.publish_metadata or {})
    finally:
        unregister_block("comment")


@pytest.mark.asyncio
async def test_a_draft_changed_outside_the_editor_is_neither_overwritten_nor_published_from_it(
    client, db, tickets,  # noqa: F811
):
    _author, headers, workspace_id = await _person(client, db, "member")
    flow = (await client.post(FLOWS, json=_body(workspace_id), headers=headers)).json()["flow"]
    await client.put(f"{FLOWS}/{flow['id']}/draft", json={"blocks": [GATHER, COMPOSE]}, headers=headers)
    draft = (await db.execute(select(FlowDefinitionVersion).join(FlowDefinition).where(
        FlowDefinition.key == flow["workflow_key"], FlowDefinitionVersion.status == "draft"))).scalar_one()
    changed = {**draft.definition_json}
    changed["nodes"] = [*changed["nodes"][:-1], {"id": "stopped", "type": "outcome", "label": "Halt",
                                                 "config": {"outcome": "blocked"}}]
    draft.definition_json = changed
    await db.commit()
    editor = (await client.get(f"{FLOWS}/{flow['id']}/editor", headers=headers)).json()
    assert (editor["editable"], editor["draft"]) == (False, None)
    for method, path, body in (("PUT", "/draft", {"blocks": [GATHER, COMPOSE, APPROVAL]}), ("POST", "/publish", None)):
        refused = await client.request(method, f"{FLOWS}/{flow['id']}{path}", json=body, headers=headers)
        assert (refused.status_code, refused.json()["detail"]["code"]) == (409, "flow_draft_not_editable"), path
    await db.refresh(draft)
    assert draft.definition_json["nodes"][-1]["label"] == "Halt" and draft.status == "draft"


def test_a_first_load_of_the_builtin_blocks_that_failed_is_tried_again(monkeypatch):
    from app.services.flows import blocks, builtin_blocks

    calls = []
    real = builtin_blocks.register_builtin_blocks

    def flaky():
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("a source module failed to import")
        real()

    monkeypatch.setattr(blocks, "_BUILTIN_LOADED", [])
    monkeypatch.setattr(builtin_blocks, "register_builtin_blocks", flaky)
    with pytest.raises(RuntimeError):
        blocks.block_specs()
    assert "gather" in [spec.kind for spec in blocks.block_specs()] and len(calls) == 2
