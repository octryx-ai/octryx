from __future__ import annotations

import uuid
from datetime import timedelta

import pytest
from sqlalchemy import insert

from app.models import Session, WorkflowRun
from app.models.runtime.secure_work import WorkItem, WorkPullRequest
from app.models.session.session_collaboration import SessionHandover
from app.time_utils import utc_now
from tests.flow_support import gateway_model  # noqa: F401 - fixture
from tests.phased_workflow_fixtures import admin_user, requester_workspace
from tests.test_flow_sources import _gathered


async def _run(db, workspace_id: str, requester_id: str, *, status: str, age_hours: float = 1, **columns) -> str:
    run_id, at = str(uuid.uuid4()), utc_now() - timedelta(hours=age_hours)
    await db.execute(insert(WorkflowRun.__table__).values(
        id=run_id, project_id=workspace_id, workflow_kind="phased", workflow_key="deploy-check", title=f"{status} run",
        requested_by=requester_id, status=status, context={}, created_at=at, updated_at=at, **columns))
    return run_id


def _item(workspace_id: str, key: str, **columns) -> WorkItem:
    return WorkItem(source_instance="octryx", source_key=key, project_id=workspace_id,
                    **{"source_type": "platform", "title": key, "work_state": "intake", **columns})


async def _workspace_with_state(db) -> tuple[object, str]:
    admin = await admin_user(db)
    workspace_id, elsewhere = await requester_workspace(db, admin), await requester_workspace(db, admin)
    await _run(db, workspace_id, admin.id, status="failed", last_error="the deploy step timed out")
    await _run(db, workspace_id, admin.id, status="paused", pause_reason="checks_failed")
    await _run(db, workspace_id, admin.id, status="running")
    await _run(db, workspace_id, admin.id, status="completed", outcome="done", age_hours=72)
    await _run(db, elsewhere, admin.id, status="failed")
    tag = uuid.uuid4().hex[:4].upper()
    epic = _item(workspace_id, f"EP-{tag}", title="Checkout revamp", issue_type="epic")
    story = _item(workspace_id, f"EP-{tag}-S1", title="New basket", epic_key=f"EP-{tag}", assignee="Ann")
    db.add_all([epic, story, _item(elsewhere, f"X-{tag}", title="Not here")])
    await db.flush()
    db.add(WorkPullRequest(work_item_id=story.id, scope_key=workspace_id, created_by=admin.id, provider="bitbucket",
                           repository_slug="shop/web", pr_id="7", pr_key="shop/web#7", pr_url="https://scm.test/pr/7",
                           title="Basket API", status="open", build_status="failed"))
    session = Session(id=str(uuid.uuid4()), user_id=admin.id, project_id=workspace_id, origin="chat")
    db.add(session)
    await db.flush()
    db.add(SessionHandover(session_id=session.id, from_user_id=admin.id, status="pending",
                           created_at=utc_now() - timedelta(hours=3)))
    await db.flush()
    return admin, workspace_id


@pytest.mark.asyncio
async def test_the_octryx_source_lists_this_workspaces_news_and_states_and_nothing_of_another(db, gateway_model):  # noqa: F811
    _admin, workspace_id = await _workspace_with_state(db)
    _admin, run = await _gathered(db, "octryx", {}, {"since": "-24h"}, workspace_id)
    items = run.context["gathered"]["desk"]["items"]
    by_kind: dict[str, list[dict]] = {}
    for item in items:
        by_kind.setdefault(item["kind"], []).append(item)
    assert sorted((item["title"], item["status"]) for item in by_kind["run"]) == [
        ("failed run", "failed"), ("paused run", "paused: checks_failed")]
    assert next(item for item in by_kind["run"] if item["status"] == "failed")["raw"]["error"] == (
        "the deploy step timed out")
    assert {item["title"] for item in by_kind["work_item"]} == {"Checkout revamp", "New basket"}
    [epic] = by_kind["epic"]
    assert epic["title"] == "Checkout revamp" and epic["status"].endswith("of 1 stories done")
    [check] = by_kind["check"]
    assert (check["id"], check["status"], check["link"], check["assignee"]) == (
        "shop/web#7", "build failed", "https://scm.test/pr/7", "Ann")
    [handover] = by_kind["handover"]
    assert handover["status"] == "stalled" and handover["link"].startswith("/chat?session_id=")
    assert not any("Not here" in item["title"] for item in items)


@pytest.mark.asyncio
async def test_the_octryx_source_lists_only_the_asked_kinds_and_refuses_one_it_does_not_have(db, gateway_model):  # noqa: F811
    _admin, workspace_id = await _workspace_with_state(db)
    _admin, run = await _gathered(db, "octryx", {}, {"kinds": ["epic", "check"]}, workspace_id)
    assert {item["kind"] for item in run.context["gathered"]["desk"]["items"]} == {"epic", "check"}
    _admin, refused = await _gathered(db, "octryx", {}, {"kinds": ["deploy"]}, workspace_id)
    assert refused.current_node_id == "stopped"
    assert "has no kind deploy" in refused.context["actions"]["desk"]["reason"]


@pytest.mark.asyncio
async def test_the_octryx_source_reads_as_the_requester_and_refuses_one_who_no_longer_sees_the_workspace(
    client, db, gateway_model,  # noqa: F811
):
    from app.models import UserProject
    from app.services.workflow_runs.sources.contract import SourceContractError, SourceRequest, normalized_query
    from app.services.workflow_runs.sources.octryx import octryx_items
    from tests.devices.device_support import member_with_headers

    _admin, workspace_id = await _workspace_with_state(db)
    _admin, run = await _gathered(db, "octryx", {}, {"kinds": ["run"]}, workspace_id)
    member, _headers = await member_with_headers(client, db, f"octryx-member-{uuid.uuid4().hex[:6]}")
    outsider, _headers = await member_with_headers(client, db, f"octryx-out-{uuid.uuid4().hex[:6]}")
    db.add(UserProject(user_id=member.id, project_id=workspace_id, role="member"))
    await db.flush()
    request = SourceRequest(workspace_id, normalized_query({"kinds": ["run"]}), run, {})
    run.requested_by = member.id  # what Work shows a member: the Workspace's runs, with their errors
    assert {item["status"] for item in (await octryx_items(db, request))["items"]} == {
        "failed", "paused: checks_failed"}
    run.requested_by = outsider.id
    with pytest.raises(SourceContractError) as refused:
        await octryx_items(db, request)
    assert refused.value.code == "source_not_allowed"


@pytest.mark.asyncio
async def test_work_items_a_customer_wrote_are_marked_external_on_the_item_and_the_gather(db, gateway_model):  # noqa: F811
    from tests.flow_support import connect

    admin = await admin_user(db)
    workspace_id = await requester_workspace(db, admin)
    await connect(db, workspace_id, "jsm", {"project_key": "HELP"})
    tag = uuid.uuid4().hex[:4].upper()
    db.add_all([
        _item(workspace_id, f"HELP-{tag}", title="Customer cannot log in", source_type="jira",
              source_project_key="HELP"),
        _item(workspace_id, f"OPS-{tag}", title="Rotate keys", source_type="jira", source_project_key="OPS"),
        _item(workspace_id, f"INC-{tag}", title="VPN outage", source_type="servicenow"),
        _item(workspace_id, f"PLT-{tag}", title="Plan sprint"),
    ])
    await db.flush()
    _admin, run = await _gathered(db, "octryx", {}, {"kinds": ["work_item"]}, workspace_id)
    gathered = run.context["gathered"]["desk"]
    assert {item["title"]: item["external"] for item in gathered["items"]} == {
        "Customer cannot log in": True, "Rotate keys": False, "VPN outage": True, "Plan sprint": False}
    assert gathered["external"] is True


@pytest.mark.asyncio
async def test_the_filters_search_the_whole_window_and_every_asked_kind_keeps_its_share(db, gateway_model):  # noqa: F811
    _admin, workspace_id = await _workspace_with_state(db)
    older = utc_now() - timedelta(hours=5)
    db.add_all([_item(workspace_id, f"N-{index}-{uuid.uuid4().hex[:4]}", title=f"Newer {index}") for index in range(4)]
               + [_item(workspace_id, f"C-{uuid.uuid4().hex[:4]}", title="Checkout copy", updated_at=older),
                  _item(workspace_id, f"E-{uuid.uuid4().hex[:4]}", title="Finished epic", issue_type="epic",
                        work_state="completed")])
    await db.flush()
    _admin, found = await _gathered(db, "octryx", {}, {"kinds": ["work_item"], "text": "checkout", "limit": 2},
                                    workspace_id)
    assert [item["title"] for item in found.context["gathered"]["desk"]["items"]] == [
        "Checkout revamp", "Checkout copy"]  # the older match is found behind four newer non-matches
    _admin, shared = await _gathered(db, "octryx", {}, {"kinds": ["work_item", "check", "epic"], "limit": 3},
                                     workspace_id)
    items = shared.context["gathered"]["desk"]["items"]
    assert [item["kind"] for item in items] == ["work_item", "check", "epic"]
    assert items[2]["title"] == "Checkout revamp"  # an Epic in a terminal Work state is not open
