from __future__ import annotations

import uuid
from datetime import timedelta
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.models import UsageEvent, WorkflowRun
from app.models.runtime.secure_work import WorkItem
from app.models.runtime.team_facts import OutcomeFactDaily, TeamFactSalt
from app.services.observability.team_facts import person_key
from app.services.secure_work.pull_requests.record_identity import identity_of
from app.services.workflow_runs import outcome, records
from app.services.workflow_runs.records import WorkflowRunError, bind_session, new_machine_session, record_event
from app.services.workflow_runs.watch_events import PR_MERGED, WatchEvent
from app.time_utils import utc_now
from tests.agent_definition_revision_fixtures import make_project
from tests.phased_workflow_fixtures import admin_user

REPOSITORY = "github:acme/payments"


async def _item(db, project_id: str) -> WorkItem:
    item = WorkItem(source_type="jira", source_instance="test", source_key=f"PAY-{uuid.uuid4().hex[:4].upper()}",
                    source_project_key="PAY", title="Totals", project_id=project_id, work_state="review",
                    epic_key="PAY-1")
    db.add(item)
    await db.flush()
    item.created_at = utc_now() - timedelta(hours=10)
    return item


async def _run(db, project_id: str, *, number: int = 7, item: WorkItem | None = None, cost: str = "0.42",
               seat: str = "1.5", repository: str = REPOSITORY, **pull_request) -> WorkflowRun:
    admin = await admin_user(db)
    item = item or await _item(db, project_id)
    run = WorkflowRun(id=str(uuid.uuid4()), project_id=project_id, workflow_kind="phased",
                      workflow_key="team-delivery", status="completed", outcome="done", work_item_id=item.id,
                      requested_by=admin.id, repository=repository, context={},
                      pull_request={"id": str(number), "branch": "feature/x",
                                    "url": f"https://github.test/acme/payments/pull/{number}",
                                    "identity": identity_of("github", "github.test", "acme/payments", number),
                                    **pull_request})
    db.add(run)
    await db.flush()
    session = await new_machine_session(db, admin, project_id, origin="worker")
    await bind_session(db, run, session)
    db.add_all([UsageEvent(session_id=session.id, user_id=admin.id, provider="bedrock", model="test-model",
                           cost=Decimal(cost)),
                UsageEvent(session_id=session.id, user_id=admin.id, provider="anthropic_seat", model="test-model",
                           cost=Decimal(seat), cost_source="seat_subscription")])
    await db.flush()
    return run


async def _rows(db, project_id: str) -> list[OutcomeFactDaily]:
    return list((await db.execute(select(OutcomeFactDaily).where(OutcomeFactDaily.project_id == project_id)))
                .scalars().all())


def _merged(number: int, reverts: str | None = None) -> WatchEvent:
    return WatchEvent(PR_MERGED, provider="github", repository="acme/payments", pr_id=str(number), reverts=reverts or "",
                      pr_url=f"https://github.test/acme/payments/pull/{number}")


@pytest.mark.asyncio
async def test_the_run_counts_review_rounds_send_backs_and_its_first_check_when_they_happen(db):
    project = await make_project(db)
    run = await _run(db, project.id)
    record_event(db, run, "pipeline_reported", detail={"state": "red"})
    record_event(db, run, "pipeline_reported", detail={"state": "green"})
    record_event(db, run, "review_verdict", detail={"verdict": "changes"})
    record_event(db, run, "review_verdict", detail={"verdict": "pass"})
    record_event(db, run, "node_entered")
    assert run.context[outcome.COUNTERS_KEY] == {"first_check": "red", "send_backs": 2, "review_rounds": 2}


@pytest.mark.asyncio
async def test_a_skipped_step_or_an_environment_gap_is_neither_a_first_check_nor_a_send_back(db):
    project = await make_project(db)
    run = await _run(db, project.id)
    record_event(db, run, "pipeline_reported", detail={"state": "skipped"})
    record_event(db, run, "pipeline_reported", detail={"state": ""})
    record_event(db, run, "pipeline_reported", detail={"state": "red", "environment": "no runtime for the tests"})
    record_event(db, run, "pipeline_reported", detail={"state": "green"})
    assert run.context[outcome.COUNTERS_KEY] == {"first_check": "green"}


@pytest.mark.asyncio
async def test_a_merge_adds_one_increment_with_rounds_lead_time_and_both_costs_apart(db):
    project = await make_project(db)
    run = await _run(db, project.id)
    record_event(db, run, "review_verdict", detail={"verdict": "pass"})
    await outcome.pull_request_facts(db, _merged(7), project_id=project.id)
    await outcome.pull_request_facts(db, _merged(7), project_id=project.id)  # the webhook delivered twice
    [row] = await _rows(db, project.id)
    assert (row.epic_key, row.repository, row.merged, row.first_pass_merged, row.merged_after_rounds_1,
            row.review_rounds_sum) == ("PAY-1", REPOSITORY, 1, 1, 1, 1)
    assert 9 * 3600 < row.lead_seconds_sum < 11 * 3600
    assert (Decimal(row.cost_api_usd_sum), Decimal(row.cost_seat_equivalent_usd_sum)) == (Decimal("0.42"),
                                                                                           Decimal("1.5"))


@pytest.mark.asyncio
async def test_a_pull_request_adopted_by_a_later_run_is_one_merge_and_one_revert(db):
    project = await make_project(db)
    first = await _run(db, project.id, number=13)
    later = await _run(db, project.id, number=13, item=await db.get(WorkItem, first.work_item_id),
                       adopted_from_run=first.id)
    later.created_at = first.created_at + timedelta(minutes=5)
    await outcome.pull_request_facts(db, _merged(13), project_id=project.id)
    await outcome.pull_request_facts(db, _merged(14, reverts="13"), project_id=project.id)
    [row] = await _rows(db, project.id)
    assert (row.merged, row.reverted) == (1, 1)
    assert outcome.OUTCOME_KEY in later.context and outcome.OUTCOME_KEY not in (first.context or {})


@pytest.mark.asyncio
async def test_a_merge_finds_its_run_however_the_repository_is_written_and_reads_no_other_repository(db):
    project = await make_project(db)
    await _run(db, project.id, number=19, repository="GitHub:Acme/Payments/")
    # Same pull request identity, another repository on the run: the scan never reads it, so it adds nothing.
    await _run(db, project.id, number=20, repository="github:acme/ledger")
    await outcome.pull_request_facts(db, _merged(19), project_id=project.id)
    await outcome.pull_request_facts(db, _merged(20), project_id=project.id)
    [row] = await _rows(db, project.id)
    assert (row.repository, row.merged) == ("GitHub:Acme/Payments/", 1)


@pytest.mark.asyncio
async def test_a_merge_without_a_review_counts_no_round(db):
    project = await make_project(db)
    run = await _run(db, project.id, number=15)
    assert await outcome.on_merged(db, run)
    [row] = await _rows(db, project.id)
    assert (row.merged, row.first_pass_merged, row.review_rounds_sum, row.merged_after_rounds_1) == (1, 1, 0, 0)


@pytest.mark.asyncio
async def test_a_run_sent_back_is_no_first_pass_and_lands_in_its_rounds_bucket(db):
    project = await make_project(db)
    run = await _run(db, project.id, number=8)
    for verdict in ("changes", "changes", "changes", "changes", "pass"):
        record_event(db, run, "review_verdict", detail={"verdict": verdict})
    assert await outcome.on_merged(db, run)
    [row] = await _rows(db, project.id)
    assert (row.first_pass_merged, row.merged_after_rounds_4plus, row.review_rounds_sum) == (0, 1, 5)


@pytest.mark.asyncio
async def test_a_revert_counts_once_on_the_day_the_change_was_merged(db):
    project = await make_project(db)
    run = await _run(db, project.id, number=9)
    await outcome.pull_request_facts(db, _merged(9), project_id=project.id)
    revert = _merged(10, reverts="9")
    await outcome.pull_request_facts(db, revert, project_id=project.id)
    await outcome.pull_request_facts(db, revert, project_id=project.id)
    [row] = await _rows(db, project.id)
    assert (row.merged, row.reverted) == (1, 1)
    assert run.context[outcome.OUTCOME_KEY]["reverted"] is True


@pytest.mark.asyncio
async def test_a_fact_that_fails_leaves_the_webhooks_own_changes_to_commit(db, monkeypatch):
    project = await make_project(db)
    run = await _run(db, project.id, number=16)
    moved = await _run(db, project.id, number=17)
    await db.commit()

    async def refused(_db, _run):
        raise WorkflowRunError("stale_owner", "This run was handed off.", 403)

    moved.status = "running"  # what the webhook's own delivery changed before the facts
    monkeypatch.setattr(records, "lock_run", refused)
    await outcome.pull_request_facts(db, _merged(16), project_id=project.id)
    await db.commit()

    await db.refresh(moved)
    assert moved.status == "running" and await _rows(db, project.id) == []
    assert outcome.OUTCOME_KEY not in (run.context or {})


@pytest.mark.asyncio
async def test_the_first_check_is_counted_once_when_the_run_ends(db):
    project = await make_project(db)
    run = await _run(db, project.id, number=11)
    record_event(db, run, "pipeline_reported", detail={"state": "green"})
    await outcome.on_run_end(db, run)
    await outcome.on_run_end(db, run)
    [row] = await _rows(db, project.id)
    assert (row.checks_first_reports, row.checks_first_green, row.merged) == (1, 1, 0)


@pytest.mark.asyncio
async def test_deleting_a_workspace_erases_its_facts_and_salt_and_writes_none_after(db):
    from app.services.project_lifecycle_service import delete_project_for_admin

    project = await make_project(db)
    run = await _run(db, project.id, number=12)
    late = await _run(db, project.id, number=18)
    await outcome.on_merged(db, run)
    await person_key(db, project.id, "jira", display="Reviewer One")
    await delete_project_for_admin(db, project_id=project.id, actor=await admin_user(db))
    await outcome.on_merged(db, late)
    assert await _rows(db, project.id) == []
    assert (await db.execute(select(TeamFactSalt).where(TeamFactSalt.project_id == project.id))).first() is None
