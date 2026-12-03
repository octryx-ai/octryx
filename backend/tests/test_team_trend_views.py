from __future__ import annotations

import uuid
from datetime import timedelta
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from app.models import WorkItem
from app.models.runtime.team_facts import TeamFactDaily
from app.services.flows.blocks import blocks_of, compile_blocks
from app.services.flows.trigger_dispatch import dispatch_pending, subscribe, unsubscribe
from app.services.observability.team_facts import add_facts, customer_key
from app.services.observability.team_trends import TEAM, TEAM_KEY, record_team_facts
from app.services.observability.trend_view import week_starts
from app.services.workflow_runs.sources.team_trends_block import posted_trends, team_trends, trends_view
from app.time_utils import utc_now
from tests.devices.device_support import user_named
from tests.flow_support import SOURCE, connect, tickets  # noqa: F401 - fixture
from tests.policy_engine_support import bearer
from tests.test_flows_api import _person
from tests.test_trigger_dispatch import _factory, scheduler  # noqa: F401 - fixture

TRENDS = "/api/v1/secure-work/trends"
ACCOUNT = "5b10a2844c20165700ede21f"
ACME = {"id": "7", "name": "Acme Retail"}


@pytest.fixture(autouse=True)
def trends():
    subscribe(record_team_facts)
    yield
    unsubscribe(record_team_facts)


async def _desk(db, workspace_id, key: str, **fields) -> WorkItem:
    item = WorkItem(project_id=workspace_id, source_type="jira", source_key=key, source_project_key="DESK",
                    title="Printer on fire", issue_type="Service request", **fields)
    db.add(item)
    await db.commit()
    return item


async def _seeded(client, db, scheduler):  # noqa: F811
    member, headers, workspace_id = await _person(client, db, "member")
    await connect(db, workspace_id, "jsm", {"project_key": "DESK"})
    people = {"people": {"assignee": {"id": ACCOUNT, "display": "Dana Example"}}}
    await _desk(db, workspace_id, "DESK-1", assignee=ACCOUNT, reporter="Pat Example",
                source_fields_json={**people, "organization": ACME})
    await _desk(db, workspace_id, "DESK-2", assignee=ACCOUNT, reporter="Pat Example",
                source_fields_json={**people, "organization": ACME})
    await _desk(db, workspace_id, "DESK-3", reporter="Lee Example")
    await dispatch_pending(_factory(db), scheduler=scheduler)
    return member, headers, workspace_id


@pytest.mark.asyncio
async def test_the_workspace_trends_show_weekly_load_and_requests_with_names_resolved_only_when_shown(
    client, db, tickets, scheduler,  # noqa: F811
):
    _member, headers, workspace_id = await _seeded(client, db, scheduler)

    response = await client.get(TRENDS, params={"project_id": workspace_id}, headers=headers)

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["weeks"] == [start.isoformat() for start in week_starts(12)]
    assert (body["team"]["opened"][-1], body["team"]["label"]) == (3, None)
    [dana] = body["people"]
    assert (dana["label"], dana["opened"][-1], sum(dana["opened"])) == ("Dana Example", 2, 2)
    customers = {row["kind"]: row for row in body["customers"]}
    assert (customers["customer"]["label"], customers["customer"]["key"], customers["customer"]["opened"][-1]) == (
        "Acme Retail", "jsm:org:7", 2)
    assert customers["requester"]["label"] == "Lee Example"
    stored = set((await db.execute(select(TeamFactDaily.subject_key))).scalars())
    assert not any("Example" in key or "Acme" in key for key in stored)


@pytest.mark.asyncio
async def test_the_team_row_counts_new_items_but_not_assignments(client, db, tickets, scheduler):  # noqa: F811
    _member, _headers, workspace_id = await _person(client, db, "member")
    item = await _desk(db, workspace_id, "OPS-1")
    item.assignee = ACCOUNT
    await db.commit()
    await dispatch_pending(_factory(db), scheduler=scheduler)

    team = (await db.execute(select(TeamFactDaily).where(TeamFactDaily.subject_kind == TEAM))).scalar_one()
    assert (team.subject_key, team.opened) == (TEAM_KEY, 1)


@pytest.mark.asyncio
async def test_trends_answer_only_inside_the_callers_workspaces(client, db, tickets, scheduler):  # noqa: F811
    _member, _headers, workspace_id = await _seeded(client, db, scheduler)
    outsider = await user_named(db, f"trends-outsider-{uuid.uuid4().hex[:6]}")
    await db.commit()

    refused = await client.get(TRENDS, params={"project_id": workspace_id}, headers=bearer(outsider.id))

    assert refused.status_code in (403, 404)


@pytest.mark.asyncio
async def test_the_trends_block_posts_moved_customers_by_organisation_and_requesters_only_by_pseudonym(
    client, db, tickets, scheduler,  # noqa: F811
):
    _member, _headers, workspace_id = await _person(client, db, "member")
    today = utc_now().date()
    lee = await customer_key(db, workspace_id, "jsm", requester="Lee Example")
    for days_ago, kind, key, opened in ((40, "customer", "jsm:org:7", 3), (5, "customer", "jsm:org:7", 9),
                                        (45, "requester", lee, 4), (40, TEAM, TEAM_KEY, 7), (5, TEAM, TEAM_KEY, 9)):
        await add_facts(db, TeamFactDaily, workspace_id=workspace_id, day=today - timedelta(days=days_ago),
                        key={"subject_kind": kind, "subject_key": key, "item_kind": ""}, opened=opened)
    await _desk(db, workspace_id, "DESK-9", reporter="Lee Example", source_fields_json={"organization": ACME})
    await connect(db, workspace_id, "jsm", {"project_key": "DESK"})
    await db.commit()
    run = SimpleNamespace(project_id=workspace_id, context={})

    outcome, route = await team_trends(db, run, {}, None)

    assert route == "succeeded" and outcome.result == {"customers": 2}
    assert [row["kind"] for row in trends_view(run)["customers"]] == ["customer", "requester"]
    posted = posted_trends(run)
    assert "- Team: opened 9 (7)" in posted
    assert "- Acme Retail: 3× the requests of the month before (9 against 3)" in posted
    assert f"- A requester \\({lee[2:8]}\\): fewer requests than the month before (0 against 4)" in posted
    assert "Lee" not in posted
    line = [{"kind": "gather", "source": SOURCE}, {"kind": "team_trends"},
            {"kind": "compose", "instruction": "Write the brief"}]
    assert [block["kind"] for block in blocks_of(compile_blocks(line))] == ["gather", "team_trends", "compose"]


@pytest.mark.asyncio
async def test_a_fact_dated_in_the_future_is_left_out_and_never_breaks_the_view(
    client, db, tickets, scheduler,  # noqa: F811
):
    _member, headers, workspace_id = await _person(client, db, "member")
    for ahead in (1, 14):  # tomorrow can still fall into this week's bar
        await add_facts(db, TeamFactDaily, workspace_id=workspace_id, day=utc_now().date() + timedelta(days=ahead),
                        key={"subject_kind": TEAM, "subject_key": TEAM_KEY, "item_kind": ""}, opened=5)
    await db.commit()

    response = await client.get(TRENDS, params={"project_id": workspace_id}, headers=headers)

    assert response.status_code == 200, response.text
    assert response.json()["team"] is None


def test_a_posted_name_is_one_escaped_bounded_line_whether_or_not_it_was_resolved():
    long_name = "Acme_Retail [EU]\n" + "x" * 200
    run = SimpleNamespace(context={"team_trends": {"t": {"days": 30, "team": {
        name: {"now": 0, "before": 0} for name in ("opened", "closed", "blocked")}, "customers": [
        {"kind": "customer", "key": "jsm:org:7_b", "label": None, "now": 3, "before": 0, "change": "rise"},
        {"kind": "customer", "key": "jsm:org:8", "label": long_name, "now": 3, "before": 0, "change": "rise"}]}}})

    lines = posted_trends(run).splitlines()

    assert lines[2] == "- A customer \\(jsm:org:7\\_b\\): 3 requests, none the month before"
    assert lines[3].startswith("- Acme\\_Retail \\[EU\\] xxx") and "\n" not in lines[3]
    assert len(lines[3]) < 170 and "…" in lines[3]
