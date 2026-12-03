from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.models.runtime.team_facts import OutcomeFactDaily, TeamFactDaily, TeamFactSalt
from app.services.observability.team_facts import add_facts, customer_key, person_key
from app.services.privacy.observability_retention import apply_observability_retention
from app.services.privacy.service import apply_retention_policies, upsert_retention_policy
from app.time_utils import utc_now
from tests.agent_definition_revision_fixtures import make_project

TODAY = date(2026, 12, 1)


def _person(day: date = TODAY, key: str = "jira:5b10a2844c20165700ede21g") -> dict:
    return {"day": day, "key": {"subject_kind": "person", "subject_key": key, "item_kind": "story"}}


@pytest.mark.asyncio
async def test_increments_of_one_day_and_key_add_up_in_one_row(db):
    project = await make_project(db)
    await add_facts(db, TeamFactDaily, workspace_id=project.id, **_person(), opened=1)
    await add_facts(db, TeamFactDaily, workspace_id=project.id, **_person(), opened=2, closed=1,
                    cycle_seconds_sum=3600, cycle_count=1)
    await add_facts(db, TeamFactDaily, workspace_id=project.id, **_person(TODAY + timedelta(days=1)), blocked=1)
    rows = (await db.execute(select(TeamFactDaily).where(TeamFactDaily.project_id == project.id)
                             .order_by(TeamFactDaily.day))).scalars().all()
    assert [(row.day, row.opened, row.closed, row.blocked, row.cycle_seconds_sum, row.cycle_count) for row in rows] \
        == [(TODAY, 3, 1, 0, 3600, 1), (TODAY + timedelta(days=1), 0, 0, 1, 0, 0)]


@pytest.mark.asyncio
async def test_api_dollars_and_seat_equivalent_stay_two_numbers(db):
    project = await make_project(db)
    key = {"epic_key": "PAY-1", "repository": "github:acme/payments"}
    for api, seat in ((Decimal("0.4200"), Decimal("1.5000")), (Decimal("0.0800"), Decimal("0"))):
        await add_facts(db, OutcomeFactDaily, workspace_id=project.id, day=TODAY, key=key, merged=1,
                        cost_api_usd_sum=api, cost_seat_equivalent_usd_sum=seat)
    row = (await db.execute(select(OutcomeFactDaily).where(OutcomeFactDaily.project_id == project.id))).scalar_one()
    assert (row.merged, Decimal(row.cost_api_usd_sum), Decimal(row.cost_seat_equivalent_usd_sum)) == (
        2, Decimal("0.5"), Decimal("1.5"))


@pytest.mark.asyncio
async def test_a_wrong_key_or_a_key_column_as_increment_is_refused(db):
    project = await make_project(db)
    with pytest.raises(ValueError):
        await add_facts(db, TeamFactDaily, workspace_id=project.id, day=TODAY, key={"subject_kind": "person"},
                        opened=1)
    with pytest.raises(ValueError):
        await add_facts(db, OutcomeFactDaily, workspace_id=project.id, day=TODAY,
                        key={"epic_key": "", "repository": ""}, epic_key=1)
    with pytest.raises(ValueError):
        await add_facts(db, OutcomeFactDaily, workspace_id=project.id, day=TODAY,
                        key={"epic_key": "", "repository": ""})


@pytest.mark.asyncio
async def test_only_an_id_the_adapter_declares_stable_is_kept_and_anything_else_is_a_workspace_pseudonym(db):
    first, second = await make_project(db), await make_project(db)
    assert await person_key(db, first.id, "jira", stable_id="5b10a2844c20165700ede21g") == \
        "jira:5b10a2844c20165700ede21g"
    for display in ("dana.example", "Dana", "DOMAIN\\dana", "dana@example.test", "Dana Example"):
        key = await person_key(db, first.id, "jira", display=display)
        assert key.startswith("p:") and "dana" not in key.lower(), display
    named = await person_key(db, first.id, "jira", display="Dana Example")
    assert named == await person_key(db, first.id, "jira", display=" dana example ")  # the same person
    assert named != await person_key(db, second.id, "jira", display="Dana Example")  # never across Workspaces
    assert await person_key(db, first.id, "jira") == ""
    salts = dict((await db.execute(select(TeamFactSalt.project_id, TeamFactSalt.salt).where(
        TeamFactSalt.project_id.in_([first.id, second.id])))).all())
    assert len(set(salts.values())) == 2 and "team_facts_salt" not in str(first.config)


@pytest.mark.asyncio
async def test_the_salt_is_made_once_and_no_project_view_returns_it(client, db):
    from tests.devices.device_support import member_with_headers

    user, headers = await member_with_headers(client, db, "facts-salt")
    from app.models.security.user import UserProject

    project = await make_project(db)
    db.add(UserProject(user_id=user.id, project_id=project.id, role="member"))
    await person_key(db, project.id, "jira", display="Dana")
    await person_key(db, project.id, "jira", display="Robin")
    [salt] = (await db.execute(select(TeamFactSalt.salt).where(TeamFactSalt.project_id == project.id))).scalars().all()
    await db.commit()
    listed = await client.get("/api/v1/projects", headers=headers)
    assert listed.status_code == 200 and project.id in listed.text and salt not in listed.text


@pytest.mark.asyncio
async def test_a_customer_is_its_organisation_id_else_a_pseudonym(db):
    project = await make_project(db)
    assert await customer_key(db, project.id, "jsm", organisation_id="42") == "jsm:org:42"
    for kwargs in ({"organisation_name": "Acme Corp"}, {"requester": "Robin Sample"}):
        key = await customer_key(db, project.id, "jsm", **kwargs)
        assert key.startswith("p:") and "Acme" not in key and "Robin" not in key
    assert await customer_key(db, project.id, "jsm") == ""


@pytest.mark.asyncio
async def test_a_key_longer_than_its_column_becomes_a_pseudonym_instead_of_failing(db):
    project = await make_project(db)
    long_repository = "github:acme/" + "x" * 400
    await add_facts(db, OutcomeFactDaily, workspace_id=project.id, day=TODAY,
                    key={"epic_key": "E" * 200, "repository": long_repository}, merged=1)
    await add_facts(db, OutcomeFactDaily, workspace_id=project.id, day=TODAY,
                    key={"epic_key": "E" * 200, "repository": long_repository}, merged=1)
    row = (await db.execute(select(OutcomeFactDaily).where(OutcomeFactDaily.project_id == project.id))).scalar_one()
    assert row.merged == 2 and row.epic_key.startswith("p:") and row.repository.startswith("p:")


@pytest.mark.asyncio
async def test_rows_older_than_the_retention_go_and_the_policy_types_are_supported(db):
    project = await make_project(db)
    old, recent = TODAY - timedelta(days=200), utc_now().date()
    for day in (old, recent):
        await add_facts(db, TeamFactDaily, workspace_id=project.id, **_person(day), opened=1)
        await add_facts(db, OutcomeFactDaily, workspace_id=project.id, day=day,
                        key={"epic_key": "", "repository": ""}, merged=1)
    cutoff = utc_now() - timedelta(days=180)
    assert await apply_observability_retention(db, entity_type="team_facts", cutoff=cutoff) == 1
    assert await apply_observability_retention(db, entity_type="sessions", cutoff=cutoff) is None
    await upsert_retention_policy(db, payload={"entity_type": "outcome_facts", "ttl_days": 180, "action": "delete"})
    await apply_retention_policies(db)
    for model in (TeamFactDaily, OutcomeFactDaily):
        days = (await db.execute(select(model.day).where(model.project_id == project.id))).scalars().all()
        assert days == [recent], model.__tablename__
