from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.models import WorkflowRun
from app.services.flows.blocks import block_specs, blocks_of, compile_blocks
from app.services.workflow_runs.actions import perform_action
from app.services.workflow_runs.sources.contract import normalized_item
from app.services.workflow_runs.sources.team_view import (
    MAX_ITEMS_PER_GROUP,
    MAX_POSTED_BYTES,
    TEAM_VIEW_KEY,
    UNASSIGNED,
    posted_section,
    team_view,
    who_does_what,
)
from tests.flow_post_support import FLOWS, bound_target, flow_body, person, teams_bot  # noqa: F401 - fixture
from tests.flow_support import SOURCE, gateway_model, tickets  # noqa: F401 - fixtures

ITEMS = [
    {"id": "SD-1", "title": "Invoice is wrong", "status": "Open", "assignee": "Dana", "customer": "Robin Sample",
     "parent": "SD-EPIC", "link": "https://jira.example.test/browse/SD-1", "external": True},
    {"id": "SD-2", "title": "Login fails", "status": "Open", "assignee": "Dana", "customer": "Robin Sample",
     "link": "https://jira.example.test/browse/SD-2", "external": True},
    {"id": "SD-3", "title": "Export is slow", "status": "Open", "assignee": None, "customer": "Kim Example",
     "parent": "SD-EPIC", "link": "https://jira.example.test/browse/SD-3", "external": True},
]


def _run(*entries: list[dict]) -> SimpleNamespace:
    gathered = {f"step{index}": {"source": "jsm", "title": f"Step {index}", "items": items}
                for index, items in enumerate(entries)}
    return SimpleNamespace(context={"gathered": gathered})


@pytest.mark.asyncio
async def test_items_are_grouped_by_person_requester_and_parent_once_each():
    run = _run(ITEMS, ITEMS[:1])  # the same item read by two steps counts once
    await who_does_what(None, run, {}, None)
    view = team_view(run)
    assert view["items"] == 3
    assert [(row["label"], row["count"]) for row in view["by_assignee"]] == [("Dana", 2), (UNASSIGNED, 1)]
    assert [(row["label"], row["count"]) for row in view["by_requester"]] == [("Robin Sample", 2), ("Kim Example", 1)]
    assert [(row["label"], row["count"]) for row in view["by_parent"]] == [("SD-EPIC", 2)]
    assert view["by_requester"][0]["external"] is True
    assert [row["unassigned"] for row in view["by_assignee"]] == [False, True]
    stored = run.context[TEAM_VIEW_KEY][TEAM_VIEW_KEY]
    assert "by_requester" not in stored and "Robin" not in str(stored)  # requester names are never stored again


@pytest.mark.asyncio
async def test_an_assignee_called_not_assigned_stays_apart_from_the_unassigned_items():
    run = _run([{"id": "A-1", "title": "t", "assignee": UNASSIGNED}, {"id": "A-2", "title": "t"}])
    await who_does_what(None, run, {}, None)
    assert [(row["label"], row["unassigned"]) for row in team_view(run)["by_assignee"]] == [
        (UNASSIGNED, False), (UNASSIGNED, True)]


@pytest.mark.asyncio
async def test_a_label_cannot_inject_markdown_and_a_long_section_ends_with_how_many_more():
    run = _run([{"id": "X-1", "title": "t", "assignee": "[click](https://evil.example.test)", "parent": "*E*"}])
    await who_does_what(None, run, {}, None)
    text = posted_section(run)
    assert "\\[click\\]\\(https://evil.example.test\\)" in text and "\\*E\\*" in text
    many = [{"id": f"OPS-{index}", "title": "t", "assignee": f"person {index % 20}", "parent": f"EPIC-{index % 20}",
             "link": f"https://jira.example.test/browse/OPS-{index}?focusedCommentId=1"} for index in range(200)]
    run = _run(many)
    await who_does_what(None, run, {}, None)
    text = posted_section(run)
    assert len(text.encode()) <= MAX_POSTED_BYTES + 200 and text.endswith("more lines on the brief page.")


@pytest.mark.asyncio
async def test_a_group_lists_a_bounded_number_of_items_and_says_how_many_more():
    many = [{"id": f"OPS-{index}", "title": "t", "assignee": "Ann", "link": f"https://x.test/OPS-{index}"}
            for index in range(MAX_ITEMS_PER_GROUP + 3)]
    run = _run(many)
    await who_does_what(None, run, {}, None)
    [row] = team_view(run)["by_assignee"]
    assert row["count"] == MAX_ITEMS_PER_GROUP + 3 and len(row["items"]) == MAX_ITEMS_PER_GROUP
    assert "and 3 more" in posted_section(run)


@pytest.mark.asyncio
async def test_a_post_names_the_team_but_never_a_requester():
    run = _run(ITEMS)
    await who_does_what(None, run, {}, None)
    text = posted_section(run)
    assert text.startswith("**Who does what**") and "- Dana: 2 ([SD-1](https://jira.example.test/browse/SD-1)" in text
    assert "Requests from 2 requester(s)" in text and "[SD-3](https://jira.example.test/browse/SD-3)" in text
    assert "Robin" not in text and "Kim" not in text
    assert posted_section(SimpleNamespace(context={})) == ""


def test_an_item_carries_its_parent_through_the_contract():
    item = normalized_item({"id": "SD-1", "title": "t", "parent": "SD-EPIC"})
    assert item["parent"] == "SD-EPIC"
    assert normalized_item({"id": "SD-2", "title": "t"})["parent"] is None


def test_the_editor_has_the_block_after_a_gather_and_reads_it_back(tickets):  # noqa: F811
    spec = next(item for item in block_specs() if item.kind == "who_does_what")
    assert spec.view()["consumes"] == ["gathered_items"] and spec.fields == ()
    line = [{"kind": "gather", "source": SOURCE}, {"kind": "who_does_what"},
            {"kind": "compose", "instruction": "Write the brief"}]
    definition = compile_blocks(line)
    node = next(node for node in definition["nodes"] if node["id"] == "who_does_what_1")
    assert node["config"]["action"] == "team.who_does_what"
    assert [block["kind"] for block in blocks_of(definition)] == ["gather", "who_does_what", "compose"]
    with pytest.raises(Exception):  # nothing gathered before it
        compile_blocks([{"kind": "who_does_what"}])


@pytest.mark.asyncio
async def test_a_member_publishes_a_flow_with_the_block_alone_and_the_approver_sees_what_is_posted(
    client, db, tickets, gateway_model, teams_bot, monkeypatch,  # noqa: F811
):
    from app.config import get_settings
    from app.services.workflow_runs.confirmation_payloads import confirmation_payload
    from app.services.workflow_runs.graph import graph_for_run

    monkeypatch.setattr(get_settings(), "four_eyes_dev_self_approval", False)
    user, headers, workspace_id = await person(client, db, "member")
    target = await bound_target(db, workspace_id, user.id)
    blocks = [{"kind": "gather", "source": SOURCE}, {"kind": "who_does_what"},
              {"kind": "compose", "instruction": "Write the brief"}, {"kind": "approval"},
              {"kind": "post", "target": target}]
    created = await client.post(FLOWS, json={"workspace_id": workspace_id, "name": "Team view", "blocks": blocks},
                                headers=headers)
    assert created.status_code == 201, created.text
    flow = created.json()["flow"]
    ran = await client.post(f"{FLOWS}/{flow['id']}/run", headers=headers)
    run = await db.get(WorkflowRun, ran.json()["run_id"])
    assert run.current_node_id == "approval_1" and run.context["who_does_what"]["who_does_what_1"]["items"] == 2
    node = (await graph_for_run(db, run)).nodes["approval_1"]
    shown = (await confirmation_payload(db, run, node))["output"]
    assert shown["posted_section"].startswith("**Who does what**") and "- Ben: 1" in shown["posted_section"]
    await perform_action(db, run, user=user, body={"action": "confirm",
                                                   "payload_hash": run.node_state["waiting"]["payload_hash"]})
    [(_reference, text)] = teams_bot.sent
    section = text[text.index("**Who does what**"):]
    assert "- Ann: 1" in section and "- Ben: 1" in section and "Acme" not in section
    assert section.startswith(shown["posted_section"])
    page = (await client.get(f"{FLOWS}/{flow['id']}/runs/{run.id}/brief", headers=headers)).json()
    assert [row["label"] for row in page["team"]["by_requester"]] == ["Acme"]
