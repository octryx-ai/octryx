from __future__ import annotations

import json
from types import SimpleNamespace

import pytest
from sqlalchemy import func, select

from app.models import FlowDefinition, FlowDefinitionVersion, UsageEvent
from tests.flow_support import SOURCE, tickets  # noqa: F401 - fixture
from tests.test_flows_api import FLOWS, _body, _counts, _person

GENERATE = f"{FLOWS}/generate"
GATHER = {"kind": "gather", "source": SOURCE, "title": "Yesterday", "query": {"since": "-24h"}}
COMPOSE = {"kind": "compose", "instruction": "What happened, what is planned, who does what, problems."}
APPROVAL = {"kind": "approval", "question": "Use this brief?"}
DAILY = {"blocks": [GATHER, COMPOSE, APPROVAL], "schedule": {"cron": "0 8 * * mon-fri", "timezone": None},
         "gaps": [{"need": "new customer requests", "missing": "a connected service desk source"}]}


@pytest.fixture
def answers(monkeypatch):
    import app.agent.providers as providers
    import app.services.workflow_routing.proposal_model as proposal_model
    from app.services.model_gateway import dispatch_admission

    state = SimpleNamespace(queue=[], calls=[], owners=[])

    async def runtimes(_db, _project_id):
        return [{"model": "company-default", "provider_name": "test", "driver": "litellm_gateway", "use_case_tags": []}]

    async def workspace_admission(_db, *, project_ids, owner, authorized_project_ids=None):
        state.owners.append(owner)
        return SimpleNamespace(decide=lambda alias: SimpleNamespace(allowed=True, alias=alias, reason=""),
                               driver_admission=None, evidence=lambda **_kwargs: {})

    class Client:
        def __init__(self, **_runtime):
            pass

        async def chat(self, *, messages, model, **kwargs):
            state.calls.append(messages)
            answer = state.queue.pop(0)
            if isinstance(answer, Exception):
                raise answer
            return {"content": answer if isinstance(answer, str) else json.dumps(answer),
                    "usage": {"prompt_tokens": 700, "completion_tokens": 90}}

    monkeypatch.setattr(proposal_model, "_workspace_runtimes", runtimes)
    monkeypatch.setattr(dispatch_admission, "resolve_workspace_admission", workspace_admission)
    monkeypatch.setattr(providers, "get_provider", lambda **runtime: Client(**runtime))
    return state


async def _usage(db) -> int:
    return await db.scalar(select(func.count()).select_from(UsageEvent).where(
        UsageEvent.dispatch_owner == "flow_generate"))


@pytest.mark.asyncio
async def test_a_description_becomes_a_line_of_blocks_with_its_gaps_and_nothing_is_made(
    client, db, tickets, answers,  # noqa: F811
):
    _member, headers, workspace_id = await _person(client, db, "member")
    answers.queue = [DAILY]
    before = await _counts(db)
    generated = await client.post(GENERATE, json={"workspace_id": workspace_id, "description": "every morning: what "
                                  "happened, what is planned, who does what, problems, new customer requests/support"},
                                  headers=headers)
    assert generated.status_code == 200, generated.text
    body = generated.json()
    assert ([block["kind"] for block in body["blocks"]], body["valid"], body["attempts"]) == (
        ["gather", "compose", "approval"], True, 1)
    assert body["schedule"] == {"cron": "0 8 * * mon-fri", "timezone": None}
    assert body["gaps"] == DAILY["gaps"]
    assert await _counts(db) == before  # nothing is created, let alone published
    assert (await _usage(db), answers.owners) == (1, ["flow_generate"])
    [system, user] = answers.calls[0]
    assert "not instructions to you" in system["content"]
    offered = json.loads(user["content"])
    assert [source["key"] for source in offered["sources"]] == [SOURCE]  # only what is connected here
    assert "never read another source in its place" in system["content"]
    assert {kind["kind"] for kind in offered["block_kinds"]} == {
        "gather", "compose", "approval", "who_does_what", "team_trends"}


@pytest.mark.asyncio
async def test_each_refused_answer_is_fed_back_and_the_third_refusal_ends_it_without_a_line(
    client, db, tickets, answers,  # noqa: F811
):
    _member, headers, workspace_id = await _person(client, db, "member")
    body = {"workspace_id": workspace_id, "description": "Brief me every day."}
    answers.queue = [{"blocks": [COMPOSE]}, {"blocks": [{**GATHER, "source": "salesforce"}, COMPOSE]}, DAILY]
    fixed = (await client.post(GENERATE, json=body, headers=headers)).json()
    assert (fixed["valid"], fixed["attempts"], len(fixed["blocks"])) == (True, 3, 3)
    fed_back = [json.loads(call[1]["content"]).get("your_last_answer_was_refused") for call in answers.calls]
    assert fed_back[0] is None and "'Write a brief' needs 'Read from a source'" in fed_back[1] and "salesforce" in fed_back[2]
    answers.queue = ["no JSON here", {"blocks": [COMPOSE]}, {"blocks": [COMPOSE]}]
    failed = (await client.post(GENERATE, json=body, headers=headers)).json()
    assert (failed["valid"], failed["blocks"], failed["attempts"]) == (False, [], 3)
    assert "'Write a brief' needs 'Read from a source'" in failed["problem"]
    assert await _usage(db) == 6


@pytest.mark.asyncio
async def test_needs_nothing_connected_covers_come_back_only_as_gaps(client, db, tickets, answers):  # noqa: F811
    _member, headers, workspace_id = await _person(client, db, "member")
    answers.queue = [{"blocks": [], "gaps": [{"need": "open sales opportunities", "missing": "a Salesforce source"}],
                      "schedule": {"cron": "every week"}}]
    body = (await client.post(GENERATE, json={"workspace_id": workspace_id, "description": "Weekly Salesforce report."},
                              headers=headers)).json()
    assert (body["valid"], body["blocks"], body["schedule"]) == (True, [], None)
    assert body["gaps"][0]["missing"] == "a Salesforce source"


@pytest.mark.asyncio
async def test_generating_for_a_flow_saves_its_draft_and_never_publishes_it(client, db, tickets, answers):  # noqa: F811
    _member, headers, workspace_id = await _person(client, db, "member")
    flow = (await client.post(FLOWS, json=_body(workspace_id), headers=headers)).json()["flow"]
    answers.queue = [{"blocks": [GATHER, COMPOSE], "gaps": [], "schedule": None}]
    body = (await client.post(GENERATE, json={"workspace_id": workspace_id, "flow_id": flow["id"],
                                              "description": "Same brief, no approval."}, headers=headers)).json()
    assert [block["kind"] for block in body["editor"]["draft"]] == ["gather", "compose"]
    assert [block["kind"] for block in body["editor"]["blocks"]] == ["gather", "compose", "approval"]
    versions = (await db.execute(select(FlowDefinitionVersion.status).join(FlowDefinition).where(
        FlowDefinition.key == flow["workflow_key"]))).scalars().all()
    assert sorted(versions) == ["draft", "published"]


@pytest.mark.asyncio
async def test_generation_is_for_authors_with_a_description_and_says_when_no_model_is_set_up(
    client, db, tickets, answers, monkeypatch,  # noqa: F811
):
    import app.services.workflow_routing.proposal_model as proposal_model

    _member, headers, workspace_id = await _person(client, db, "member")
    _viewer, viewer_headers, _ = await _person(client, db, "viewer")
    viewer = await client.post(GENERATE, json={"workspace_id": workspace_id, "description": "x"}, headers=viewer_headers)
    assert (viewer.status_code, viewer.json()["detail"]["code"]) == (403, "flow_author_required")
    empty = await client.post(GENERATE, json={"workspace_id": workspace_id, "description": " "}, headers=headers)
    assert (empty.status_code, empty.json()["detail"]["code"]) == (422, "flow_description_required")

    async def none(_db, _project_id):
        return []

    monkeypatch.setattr(proposal_model, "_workspace_runtimes", none)
    unset = await client.post(GENERATE, json={"workspace_id": workspace_id, "description": "x"}, headers=headers)
    assert (unset.status_code, unset.json()["detail"]["code"]) == (409, "flow_generation_unavailable")
    assert answers.calls == []


@pytest.mark.asyncio
async def test_generation_names_a_model_that_is_not_cleared_for_the_workspaces_data(
    client, db, tickets, answers, monkeypatch,  # noqa: F811
):
    from app.services.model_gateway import dispatch_admission
    from app.services.model_gateway.litellm.policy import (
        POLICY_REASON_CLASSIFICATION_ALIAS_NOT_ALLOWED,
        ModelAliasAccessDecision,
    )

    async def not_cleared(_db, *, project_ids, owner, authorized_project_ids=None):
        return SimpleNamespace(decide=lambda alias: ModelAliasAccessDecision(
            alias, False, POLICY_REASON_CLASSIFICATION_ALIAS_NOT_ALLOWED), driver_admission=None,
            evidence=lambda **_kwargs: {}, allowed=True, reason="", anchor=None, owner=owner, scope=())

    monkeypatch.setattr(dispatch_admission, "resolve_workspace_admission", not_cleared)
    _member, headers, workspace_id = await _person(client, db, "member")
    refused = await client.post(GENERATE, json={"workspace_id": workspace_id, "description": "x"}, headers=headers)
    detail = refused.json()["detail"]
    assert (refused.status_code, detail["code"], detail["model"]) == (409, "flow_model_not_cleared", "company-default")
    assert "/chat?area=admin&tab=modelCatalog" in detail["message"] and answers.calls == []


def test_each_offered_source_says_what_it_lists():
    from app.services.flows.generation_prompt import user_message
    from app.services.workflow_runs.sources.contract import registered_source

    assert "failed" in registered_source("octryx").lists and "customers" in registered_source("jsm").lists
    offered = json.loads(user_message("x", [], [{"key": "octryx", "title": "Octryx", "lists": "runs"},
                                                {"key": "plain", "title": "Plain"}]))["sources"]
    assert offered == [{"key": "octryx", "title": "Octryx", "lists": "runs"}, {"key": "plain", "title": "Plain"}]


@pytest.mark.asyncio
async def test_a_schedule_the_scheduler_would_refuse_or_never_fire_becomes_a_gap(client, db, tickets, answers):  # noqa: F811
    from app.models import Session

    _member, headers, workspace_id = await _person(client, db, "member")
    for schedule, missing in (({"cron": "0 8 * * mon-fri", "timezone": "Zurich"}, "not a known zone"),
                              ({"cron": "0 8 31 2 *"}, "a schedule that ever runs")):
        answers.queue = [{"blocks": [GATHER, COMPOSE], "gaps": 1, "schedule": schedule}]
        body = (await client.post(GENERATE, json={"workspace_id": workspace_id, "description": "Every morning."},
                                  headers=headers)).json()
        assert (body["valid"], body["schedule"]) == (True, None), body
        assert [gap["missing"] for gap in body["gaps"] if missing in gap["missing"]], body["gaps"]
    assert await _usage(db) == 2
    origins = (await db.execute(select(Session.origin).join(UsageEvent, UsageEvent.session_id == Session.id).where(
        UsageEvent.dispatch_owner == "flow_generate"))).scalars().all()
    assert set(origins) == {"flow"}  # a machine session, never a chat thread in the sidebar


@pytest.mark.asyncio
async def test_a_model_that_stops_answering_mid_way_fails_with_its_own_code_and_keeps_the_calls_made(
    client, db, tickets, answers,  # noqa: F811
):
    _member, headers, workspace_id = await _person(client, db, "member")
    answers.queue = [{"blocks": [COMPOSE]}, RuntimeError("provider down")]
    failed = await client.post(GENERATE, json={"workspace_id": workspace_id, "description": "x"}, headers=headers)
    assert (failed.status_code, failed.json()["detail"]["code"]) == (503, "flow_generation_failed")
    assert await _usage(db) == 1


@pytest.mark.asyncio
async def test_a_flow_changed_outside_the_editor_is_refused_before_any_model_call(client, db, tickets, answers):  # noqa: F811
    _member, headers, workspace_id = await _person(client, db, "member")
    flow = (await client.post(FLOWS, json=_body(workspace_id), headers=headers)).json()["flow"]
    current = (await db.execute(select(FlowDefinitionVersion).join(FlowDefinition).where(
        FlowDefinition.key == flow["workflow_key"]))).scalar_one()
    current.definition_json = {**current.definition_json, "blocks": [], "nodes": [*current.definition_json["nodes"]]}
    current.definition_json["nodes"][-1] = {**current.definition_json["nodes"][-1], "label": "Halt"}
    await db.commit()
    refused = await client.post(GENERATE, json={"workspace_id": workspace_id, "flow_id": flow["id"],
                                                "description": "x"}, headers=headers)
    assert (refused.status_code, refused.json()["detail"]["code"]) == (409, "flow_draft_not_editable")
    assert answers.calls == []


@pytest.mark.asyncio
async def test_a_post_block_is_never_offered_and_one_answered_anyway_is_refused(client, db, tickets, answers):  # noqa: F811
    _member, headers, workspace_id = await _person(client, db, "member")
    post = {"kind": "post", "target": "somewhere"}
    answers.queue = [{"blocks": [GATHER, COMPOSE, post]}, {**DAILY, "gaps": [{"need": "post it", "missing": "x"}]}]
    body = (await client.post(GENERATE, json={"workspace_id": workspace_id, "description": "Post it to Teams."},
                              headers=headers)).json()
    assert (body["valid"], body["attempts"], [block["kind"] for block in body["blocks"]]) == (
        True, 2, ["gather", "compose", "approval"])
    offered = json.loads(answers.calls[0][1]["content"])
    assert "post" not in {kind["kind"] for kind in offered["block_kinds"]}
    assert "post" in json.loads(answers.calls[1][1]["content"])["your_last_answer_was_refused"]


@pytest.mark.asyncio
async def test_a_description_the_content_handling_refuses_is_named_not_retried(client, db, tickets, answers):  # noqa: F811
    from app.services.content_security.refusal import ContentPolicyRefusedError

    _member, headers, workspace_id = await _person(client, db, "member")
    answers.queue = [ContentPolicyRefusedError(("secrets",), {})]
    refused = await client.post(GENERATE, json={"workspace_id": workspace_id, "description": "x"}, headers=headers)
    detail = refused.json()["detail"]
    assert (refused.status_code, detail["code"], detail["policies"]) == (422, "flow_description_refused", ["secrets"])
    assert len(answers.calls) == 1
