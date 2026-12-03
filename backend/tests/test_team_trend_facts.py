from __future__ import annotations

import uuid
from datetime import timedelta

import pytest
from sqlalchemy import select, update

from app.models import AuditLog, TriggerEvent, UserProject, WorkItem
from app.models.runtime.team_facts import TeamFactDaily
from app.services.flows import trigger_dispatch
from app.services.flows.trigger_catalog import bindable_types
from app.services.flows.trigger_dispatch import dispatch_pending, subscribe, unsubscribe
from app.services.linked_accounts.contract import ATLASSIAN
from app.services.linked_accounts.store import save_account
from app.services.observability.team_facts import customer_key, person_key
from app.services.observability.team_trends import record_team_facts
from app.services.privacy.personal_records import delete_personal_records
from app.time_utils import utc_now
from tests.devices.device_support import user_named
from tests.flow_support import connect, tickets  # noqa: F401 - fixture
from tests.policy_engine_support import bearer
from tests.test_flows_api import _person
from tests.test_trigger_dispatch import _factory, scheduler  # noqa: F401 - fixture

FORGET = "/api/v1/secure-work/outcomes/forget-person"
ACCOUNT_ID = "5b10a2844c20165700ede21f"


@pytest.fixture(autouse=True)
def trends():
    subscribe(record_team_facts)
    yield
    unsubscribe(record_team_facts)


async def _facts(db, workspace_id) -> dict[tuple[str, str], dict]:
    rows = (await db.execute(select(TeamFactDaily).where(TeamFactDaily.project_id == workspace_id,
                                                         TeamFactDaily.subject_kind != "team"))).scalars().all()
    summed: dict[tuple[str, str], dict] = {}
    for row in rows:
        into = summed.setdefault((row.subject_kind, row.subject_key), {
            "opened": 0, "closed": 0, "blocked": 0, "cycle_seconds_sum": 0, "cycle_count": 0, "days": set()})
        for name in ("opened", "closed", "blocked", "cycle_seconds_sum", "cycle_count"):
            into[name] += getattr(row, name)
        into["days"].add(row.day)
    return summed


async def _desk_request(db, workspace_id, **fields) -> WorkItem:
    await connect(db, workspace_id, "jsm", {"project_key": "DESK"})
    item = WorkItem(project_id=workspace_id, source_type="jira", source_key=f"DESK-{uuid.uuid4().hex[:4]}",
                    source_project_key="DESK", title="Printer on fire", issue_type="Service request",
                    reporter="Acme customer", **fields)
    db.add(item)
    await db.commit()
    return item


async def _change(db, scheduler, item, **fields) -> None:  # noqa: F811
    for name, value in fields.items():
        setattr(item, name, value)
    await db.commit()
    await dispatch_pending(_factory(db), scheduler=scheduler)


@pytest.mark.asyncio
async def test_a_desk_request_counts_for_its_customer_and_its_assignee_under_keys_never_names(
    client, db, tickets, scheduler,  # noqa: F811
):
    _member, _headers, workspace_id = await _person(client, db, "member")
    item = await _desk_request(db, workspace_id, source_created_at=utc_now() - timedelta(days=3))
    await dispatch_pending(_factory(db), scheduler=scheduler)
    await _change(db, scheduler, item, assignee="dana.example")
    await _change(db, scheduler, item, work_state="blocked")
    await _change(db, scheduler, item, work_state="done")
    await _change(db, scheduler, item, title="Printer still on fire")

    facts = await _facts(db, workspace_id)
    person = await person_key(db, workspace_id, "jsm", display="dana.example")
    customer = await customer_key(db, workspace_id, "jsm", requester="Acme customer")
    assert set(facts) == {("person", person), ("requester", customer)}
    assert all("dana" not in key and "Acme" not in key for _kind, key in facts)
    assert {name: facts[("requester", customer)][name] for name in ("opened", "closed", "blocked", "cycle_count")} == {
        "opened": 1, "closed": 1, "blocked": 1, "cycle_count": 1}
    assert facts[("requester", customer)]["days"] == {(utc_now() - timedelta(days=3)).date(), utc_now().date()}
    assert 3 * 86400 - 60 <= facts[("requester", customer)]["cycle_seconds_sum"] <= 3 * 86400 + 60
    assert {name: facts[("person", person)][name] for name in ("opened", "closed", "blocked", "cycle_count")} == {
        "opened": 1, "closed": 1, "blocked": 1, "cycle_count": 1}


@pytest.mark.asyncio
async def test_an_internal_item_counts_its_assignee_only_and_the_service_desk_shares_jiras_people(
    client, db, tickets, scheduler,  # noqa: F811
):
    _member, _headers, workspace_id = await _person(client, db, "member")
    db.add(WorkItem(project_id=workspace_id, source_type="jira", source_key="OPS-1", source_project_key="OPS",
                    title="Our own task", assignee="dana.example", reporter="Lee Example"))
    await db.commit()
    await _desk_request(db, workspace_id, assignee="dana.example")
    await dispatch_pending(_factory(db), scheduler=scheduler)

    facts = await _facts(db, workspace_id)
    person = await person_key(db, workspace_id, "jira", display="dana.example")
    assert facts[("person", person)]["opened"] == 2
    assert [kind for kind, _key in facts].count("requester") == 1  # the desk's requester, never an internal reporter
    assert "work_item.lane_changed" not in {event_type.type for event_type in await bindable_types(db, workspace_id)}


@pytest.mark.asyncio
async def test_an_imported_closed_item_counts_opened_and_closed_on_its_own_days(
    client, db, tickets, scheduler,  # noqa: F811
):
    _member, _headers, workspace_id = await _person(client, db, "member")
    created, closed = utc_now() - timedelta(days=20), utc_now() - timedelta(days=5)
    await _desk_request(db, workspace_id, work_state="done", source_created_at=created,
                        last_source_updated_at=closed)
    await dispatch_pending(_factory(db), scheduler=scheduler)

    rows = (await db.execute(select(TeamFactDaily).where(TeamFactDaily.project_id == workspace_id))).scalars().all()
    assert {(row.day, row.opened, row.closed, row.cycle_count) for row in rows} == {
        (created.date(), 1, 0, 0), (closed.date(), 0, 1, 1)}


@pytest.mark.asyncio
async def test_an_event_counts_only_in_the_pass_that_marks_it_and_a_failing_subscriber_stops_nothing(
    client, db, tickets, scheduler, monkeypatch,  # noqa: F811
):
    _member, _headers, workspace_id = await _person(client, db, "member")
    deliver = trigger_dispatch.deliver_event

    async def another_pass_finished_first(db_, event, scheduler_):
        delivered = await deliver(db_, event, scheduler_)
        await db_.execute(update(TriggerEvent).where(TriggerEvent.id == event.id).values(dispatched_at=utc_now()))
        return delivered

    monkeypatch.setattr(trigger_dispatch, "deliver_event", another_pass_finished_first)
    await _desk_request(db, workspace_id)
    await dispatch_pending(_factory(db), scheduler=scheduler)
    assert await _facts(db, workspace_id) == {}

    monkeypatch.setattr(trigger_dispatch, "deliver_event", deliver)

    async def broken(_db, _event):
        raise RuntimeError("subscriber down")

    subscribe(broken)
    try:
        item = await _desk_request(db, workspace_id)
        await dispatch_pending(_factory(db), scheduler=scheduler)
    finally:
        unsubscribe(broken)
    customer = await customer_key(db, workspace_id, "jsm", requester="Acme customer")
    assert (await _facts(db, workspace_id))[("requester", customer)]["opened"] == 1
    pending = await db.scalar(select(TriggerEvent.id).where(TriggerEvent.subject_id == item.id,
                                                            TriggerEvent.dispatched_at.is_(None)))
    assert pending is None


@pytest.mark.asyncio
async def test_a_workspace_admin_erases_a_persons_facts_and_the_audit_keeps_no_name(
    client, db, tickets, scheduler,  # noqa: F811
):
    member, _headers, workspace_id = await _person(client, db, "member")
    await _desk_request(db, workspace_id, assignee="dana.example")
    await dispatch_pending(_factory(db), scheduler=scheduler)
    admin = await user_named(db, f"trends-admin-{uuid.uuid4().hex[:6]}")
    db.add(UserProject(user_id=admin.id, project_id=workspace_id, role="admin"))
    await db.commit()

    refused = await client.post(FORGET, json={"project_id": workspace_id, "identifier": "Acme customer"},
                                headers=bearer(member.id))
    erased = await client.post(FORGET, json={"project_id": workspace_id, "identifier": "Acme customer"},
                               headers=bearer(admin.id))

    assert refused.status_code == 403
    assert erased.status_code == 200, erased.text
    assert erased.json() == {"erased_rows": 1}
    assert [kind for kind, _key in await _facts(db, workspace_id)] == ["person"]
    audit = (await db.execute(select(AuditLog).where(AuditLog.action == "team_facts.person_erased"))).scalar_one()
    assert (audit.resource_id, audit.details) == (workspace_id, {"rows": 1})


@pytest.mark.asyncio
async def test_deleting_an_octryx_user_erases_the_facts_counted_under_their_identifiers(
    client, db, tickets, scheduler,  # noqa: F811
):
    _member, _headers, workspace_id = await _person(client, db, "member")
    person = await user_named(db, f"trends-dana-{uuid.uuid4().hex[:6]}")
    await _desk_request(db, workspace_id, assignee=person.email)
    await dispatch_pending(_factory(db), scheduler=scheduler)

    await delete_personal_records(db, person.id)
    await db.commit()

    assert [kind for kind, _key in await _facts(db, workspace_id)] == ["requester"]


@pytest.mark.asyncio
async def test_deleting_a_user_erases_the_facts_counted_under_their_linked_jira_account(
    client, db, tickets, scheduler,  # noqa: F811
):
    _member, _headers, workspace_id = await _person(client, db, "member")
    person = await user_named(db, f"trends-lee-{uuid.uuid4().hex[:6]}")
    await save_account(db, user_id=person.id, platform_key=ATLASSIAN, identifier=ACCOUNT_ID, display_name=None,
                       actor_id=person.id)
    db.add(WorkItem(project_id=workspace_id, source_type="jira", source_key="OPS-2", source_project_key="OPS",
                    title="Rotate the keys", assignee=ACCOUNT_ID))
    await db.commit()
    await dispatch_pending(_factory(db), scheduler=scheduler)
    assert [kind for kind, _key in await _facts(db, workspace_id)] == ["person"]

    await delete_personal_records(db, person.id)
    await db.commit()

    assert await _facts(db, workspace_id) == {}


@pytest.mark.asyncio
async def test_each_lane_move_of_a_synced_item_counts_while_its_source_stamp_stays(
    client, db, tickets, scheduler,  # noqa: F811
):
    _member, _headers, workspace_id = await _person(client, db, "member")
    item = await _desk_request(db, workspace_id, last_source_updated_at=utc_now() - timedelta(hours=2))
    await dispatch_pending(_factory(db), scheduler=scheduler)
    for lane in ("blocked", "development", "blocked"):
        await _change(db, scheduler, item, work_state=lane)

    customer = await customer_key(db, workspace_id, "jsm", requester="Acme customer")
    assert (await _facts(db, workspace_id))[("requester", customer)]["blocked"] == 2
