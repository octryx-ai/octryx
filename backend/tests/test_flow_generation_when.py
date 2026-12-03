from __future__ import annotations

import json

import pytest

from app.models import Task
from app.services.flows.trigger_catalog import EventType
from app.services.flows.trigger_when import binding_of
from tests.flow_support import SOURCE, tickets  # noqa: F401 - fixture
from tests.test_flow_generation import COMPOSE, GATHER, GENERATE, answers  # noqa: F401 - fixture
from tests.test_flows_api import FLOWS, _body, _person

CREATED = {"type": "work_item.created", "source": SOURCE, "filter": {"text": "P1"}}


@pytest.mark.asyncio
async def test_a_change_in_the_description_comes_back_as_a_checked_when_proposal(
    client, db, tickets, answers,  # noqa: F811
):
    _member, headers, workspace_id = await _person(client, db, "member")
    answers.queue = [{"blocks": [GATHER, COMPOSE], "gaps": [], "schedule": None, "when": [CREATED]}]

    body = (await client.post(GENERATE, json={"workspace_id": workspace_id, "description":
                                              "When a new P1 ticket comes in, brief the on-call lead."},
                              headers=headers)).json()

    assert body["valid"] is True
    assert body["when"] == [{"type": "work_item.created", "source": SOURCE, "filter": {"text": "P1"},
                             "quiet_minutes": 0, "external": False}]  # an internal source: not outside content
    offered = json.loads(answers.calls[0][1]["content"])["when_types"]
    assert any(item["type"] == "work_item.created" and "text" in item["filterable"] for item in offered)


@pytest.mark.asyncio
async def test_an_unknown_type_or_filter_is_fed_back_and_the_third_refusal_ends_it_without_a_when(
    client, db, tickets, answers,  # noqa: F811
):
    _member, headers, workspace_id = await _person(client, db, "member")
    line = {"blocks": [GATHER, COMPOSE], "gaps": [], "schedule": None}
    answers.queue = [{**line, "when": [{"type": "mail.received"}]},
                     {**line, "when": [{"type": "octryx.run.failed", "filter": {"customer": "demo-shop"}}]},
                     {**line, "when": [{"type": "octryx.run.failed"}]}]

    body = (await client.post(GENERATE, json={"workspace_id": workspace_id, "description": "Whenever a run fails."},
                              headers=headers)).json()

    fed_back = [json.loads(call[1]["content"]).get("your_last_answer_was_refused") for call in answers.calls]
    assert "'mail.received' is not a change" in fed_back[1] and "cannot be filtered by customer" in fed_back[2]
    assert (body["valid"], body["attempts"], [item["type"] for item in body["when"]]) == (
        True, 3, ["octryx.run.failed"])
    answers.queue = [{**line, "when": [{"type": "nope"}]}] * 3
    failed = (await client.post(GENERATE, json={"workspace_id": workspace_id, "description": "On anything."},
                                headers=headers)).json()
    assert (failed["valid"], failed["when"], failed["blocks"]) == (False, [], [])


@pytest.mark.asyncio
async def test_generating_for_a_flow_never_arms_its_proposed_when(client, db, tickets, answers):  # noqa: F811
    _member, headers, workspace_id = await _person(client, db, "member")
    flow = (await client.post(FLOWS, json=_body(workspace_id), headers=headers)).json()["flow"]
    answers.queue = [{"blocks": [GATHER, COMPOSE], "gaps": [], "schedule": None, "when": [CREATED]}]

    body = (await client.post(GENERATE, json={"workspace_id": workspace_id, "flow_id": flow["id"],
                                              "description": "When a new P1 ticket comes in."}, headers=headers)).json()

    assert body["when"][0]["type"] == "work_item.created" and body["editor"]["draft"]
    task = await db.get(Task, flow["id"])
    await db.refresh(task)
    assert "when" not in dict(dict(task.config or {}).get("flow") or {})  # only the person's own click arms it


def test_a_filter_field_only_a_plugin_type_offers_is_kept():
    mail = EventType("plugin:octryx.mail-inbox:mail.received", "A mail arrives", "mail",
                     ("text", "mailbox"), True)

    bound = binding_of([mail], {"type": mail.type, "filter": {"mailbox": "support", "text": "invoice"}})

    assert bound["filter"] == {"mailbox": "support", "text": "invoice"}
