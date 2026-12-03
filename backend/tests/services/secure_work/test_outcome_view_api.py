from __future__ import annotations

import uuid
from datetime import timedelta
from decimal import Decimal

from app.models import Project, UserProject, WorkItem
from app.models.runtime.team_facts import OutcomeFactDaily
from app.services.observability.team_facts import add_facts
from app.time_utils import utc_now
from tests.devices.device_support import user_named
from tests.policy_engine_support import bearer

PROGRESS = "/api/v1/secure-work/work-items/{}/progress"
OUTCOMES = "/api/v1/secure-work/outcomes"
REPOSITORY = "github:acme/app"


async def _merge(db, project_id: str, epic_key: str, *, days_ago: int = 0, rounds: int = 1, send_back: bool = False,
                 hours: int = 10, api: str = "0.40", seat: str = "2.00", reverted: int = 0) -> None:
    bucket = {} if not rounds else {f"merged_after_rounds_{rounds}" if rounds <= 3 else "merged_after_rounds_4plus": 1}
    await add_facts(db, OutcomeFactDaily, workspace_id=project_id, day=utc_now().date() - timedelta(days=days_ago),
                    key={"epic_key": epic_key, "repository": REPOSITORY}, merged=1, review_rounds_sum=rounds,
                    first_pass_merged=0 if send_back else 1, lead_seconds_sum=hours * 3600, reverted=reverted,
                    cost_api_usd_sum=Decimal(api), cost_seat_equivalent_usd_sum=Decimal(seat), **bucket,
                    checks_first_reports=1, checks_first_green=0 if send_back else 1)


async def _workspace(db) -> Project:
    project = Project(name=f"oc2-{uuid.uuid4().hex[:6]}", config={})
    db.add(project)
    await db.flush()
    return project


async def _seeded(db) -> Project:
    project = await _workspace(db)
    await _merge(db, project.id, "EP-1")
    await _merge(db, project.id, "EP-1", rounds=3, send_back=True, hours=30, api="0.60", seat="4.00", reverted=1)
    await _merge(db, project.id, "EP-2", rounds=5, send_back=True, hours=50, api="1.00", seat="0")
    await _merge(db, project.id, "", rounds=0, hours=4, api="0.20", seat="0")
    await _merge(db, project.id, "EP-1", days_ago=200)
    other = await _workspace(db)
    await _merge(db, other.id, "EP-1", api="9.00")
    await db.commit()
    return project


async def test_the_epic_progress_carries_the_outcome_of_that_epic_only(client, auth_headers, db):
    project = await _seeded(db)
    epic = WorkItem(project_id=project.id, source_type="manual", source_instance="oc2", source_key="EP-1",
                    title="EP-1", sync_state="imported", work_state="intake", issue_type="Epic")
    db.add(epic)
    await db.commit()

    response = await client.get(PROGRESS.format(epic.id), headers=auth_headers)

    assert response.status_code == 200, response.text
    outcome = response.json()["outcome"]
    assert (outcome["days"], outcome["merged"], outcome["first_pass_rate"], outcome["review_rounds_avg"],
            outcome["lead_hours_avg"]) == (90, 2, 0.5, 2.0, 20.0)
    assert (outcome["merged_after_rounds"], outcome["merged_unreviewed"]) == ({"1": 1, "2": 0, "3": 1, "4+": 0}, 0)
    assert (outcome["reverted"], outcome["revert_rate"], outcome["first_time_green_rate"]) == (1, 0.5, 0.5)
    assert (outcome["cost_api_usd_per_merged"], outcome["cost_seat_equivalent_usd_per_merged"]) == (0.5, 3.0)


async def test_the_workspace_view_sums_every_epic_and_lists_each(client, auth_headers, db):
    project = await _seeded(db)

    response = await client.get(OUTCOMES, params={"project_id": project.id}, headers=auth_headers)

    assert response.status_code == 200, response.text
    body = response.json()
    assert (body["merged"], body["merged_after_rounds"]["4+"], body["merged_unreviewed"],
            body["cost_api_usd_per_merged"]) == (4, 1, 1, 0.55)
    assert [(epic["epic_key"], epic["merged"]) for epic in body["epics"]] == [("EP-1", 2), ("EP-2", 1)]

    week = await client.get(OUTCOMES, params={"project_id": project.id, "days": 1}, headers=auth_headers)
    assert week.json()["days"] == 1 and week.json()["merged"] == 4


async def test_a_workspace_without_merges_shows_no_rates(client, auth_headers, db):
    project = await _workspace(db)
    await db.commit()

    body = (await client.get(OUTCOMES, params={"project_id": project.id}, headers=auth_headers)).json()

    assert (body["merged"], body["first_pass_rate"], body["cost_api_usd_per_merged"], body["epics"]) == (0, None,
                                                                                                         None, [])


async def test_a_workspace_the_reader_is_not_a_member_of_is_refused(client, db):
    project = await _seeded(db)
    reader = await user_named(db, f"oc2-reader-{uuid.uuid4().hex[:6]}")
    own = await _workspace(db)
    db.add(UserProject(user_id=reader.id, project_id=own.id, role="member"))
    await db.commit()

    outside = await client.get(OUTCOMES, params={"project_id": project.id}, headers=bearer(reader.id))
    inside = await client.get(OUTCOMES, params={"project_id": own.id}, headers=bearer(reader.id))

    assert outside.status_code == 403 and "EP-1" not in outside.text
    assert inside.status_code == 200 and inside.json()["merged"] == 0
