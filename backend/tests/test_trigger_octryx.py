from __future__ import annotations

import uuid
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from app.models import TriggerEvent, WorkflowRun
from app.models.runtime.secure_work import WorkItem, WorkPullRequest
from app.services.flows import trigger_octryx
from app.services.flows.trigger_dispatch import dispatch_pending
from app.services.flows.trigger_outbox import running
from tests.flow_support import tickets  # noqa: F401 - fixture
from tests.phased_workflow_fixtures import admin_user, requester_workspace
from tests.test_trigger_dispatch import _factory, _flow_with_when, scheduler  # noqa: F401 - fixture


async def _events(db, workspace_id, type_=None) -> list[TriggerEvent]:
    # Octryx's own events only: a Work item the test writes emits its work_item.* events too.
    query = select(TriggerEvent).where(TriggerEvent.project_id == workspace_id, TriggerEvent.type.like("octryx.%"))
    if type_:
        query = query.where(TriggerEvent.type == type_)
    return list((await db.execute(query.order_by(TriggerEvent.created_at))).scalars())


async def _run(db, workspace_id, requester_id, **columns) -> WorkflowRun:
    run = WorkflowRun(project_id=workspace_id, workflow_kind="phased", workflow_key="deploy-check",
                      title="Deploy check", requested_by=requester_id, **{"status": "running", **columns})
    db.add(run)
    await db.commit()
    return run


async def _workspace(db) -> tuple[object, str]:
    admin = await admin_user(db)
    workspace_id = await requester_workspace(db, admin)
    await db.commit()
    return admin, workspace_id


async def _pull_request(db, workspace_id, admin, **columns) -> WorkPullRequest:
    item = WorkItem(project_id=workspace_id, source_type="platform", source_instance="octryx",
                    source_key=f"PR-ITEM-{uuid.uuid4().hex[:8]}", title="Basket", assignee="Ann")
    db.add(item)
    await db.flush()
    pr = WorkPullRequest(work_item_id=item.id, scope_key=workspace_id, created_by=admin.id, provider="bitbucket",
                         repository_slug="shop/web", pr_key="shop/web#7", pr_url="https://scm.test/pr/7",
                         title="Basket API", source_branch="feat/basket", **{"pr_id": "7", **columns})
    db.add(pr)
    return pr


@pytest.mark.asyncio
async def test_a_run_that_fails_emits_once_as_its_own_cause_and_a_rolled_back_failure_emits_nothing(db):
    admin, workspace_id = await _workspace(db)
    run = await _run(db, workspace_id, admin.id)
    run.status, run.last_error = "failed", "the deploy step timed out"
    await db.commit()
    [failed] = await _events(db, workspace_id)
    assert (failed.type, failed.subject_kind, failed.subject_id, failed.dedupe_key, failed.caused_by_run,
            failed.external, failed.source) == (trigger_octryx.RUN_FAILED, "run", run.id, f"run:{run.id}:failed",
                                               run.id, False, "octryx")
    assert (failed.data["error"], failed.data["kind"], failed.data["link"]) == (
        "the deploy step timed out", "deploy-check", f"/chat?area=work&work_view=runs&run_id={run.id}")
    run.last_error = "a later note"
    await db.commit()
    other = await _run(db, workspace_id, admin.id)
    other.status = "failed"
    await db.flush()
    await db.rollback()
    assert len(await _events(db, workspace_id)) == 1


@pytest.mark.asyncio
async def test_a_paused_run_says_why_and_who_is_needed_and_each_pause_is_its_own_event(db):
    admin, workspace_id = await _workspace(db)
    run = await _run(db, workspace_id, admin.id)
    # As the approval path sets it: the row changes without pause_run, the event still comes from the row.
    run.status, run.pause_reason = "paused", "checks_failed"
    run.node_state = {"pause": {"cause": "person", "message": "Two checks failed."}}
    await db.commit()
    [paused] = await _events(db, workspace_id)
    assert paused.type == trigger_octryx.RUN_PAUSED
    assert paused.dedupe_key.startswith(f"run:{run.id}:paused:checks_failed:")
    assert (paused.data["status"], paused.data["needed"], paused.data["message"]) == (
        "checks_failed", "person", "Two checks failed.")
    run.status = "paused"
    await db.commit()
    run.status = "running"
    await db.commit()
    run.status = "paused"
    await db.commit()
    assert len(await _events(db, workspace_id, trigger_octryx.RUN_PAUSED)) == 2


@pytest.mark.asyncio
async def test_a_change_inside_a_runs_step_carries_that_run_as_its_cause(db):
    admin, workspace_id = await _workspace(db)
    step = await _run(db, workspace_id, admin.id)
    child = await _run(db, workspace_id, admin.id)
    with running(step.id, db):
        child.status = "failed"
        pr = await _pull_request(db, workspace_id, admin)
    await db.commit()
    events = {event.type: event for event in await _events(db, workspace_id)}
    failed, opened = events[trigger_octryx.RUN_FAILED], events[trigger_octryx.PR_OPENED]
    assert (failed.caused_by_run, failed.data["caused_within_run"]) == (child.id, step.id)
    assert opened.caused_by_run == step.id and pr.id


@pytest.mark.asyncio
async def test_a_pull_request_emits_opened_once_and_a_red_build_per_head(db):
    admin, workspace_id = await _workspace(db)
    pr = await _pull_request(db, workspace_id, admin, run_id="the-opening-run")
    await db.commit()
    [opened] = await _events(db, workspace_id)
    assert (opened.type, opened.subject_kind, opened.subject_id, opened.dedupe_key, opened.caused_by_run) == (
        trigger_octryx.PR_OPENED, "pull_request", pr.id, f"pr:{pr.id}:opened", "the-opening-run")
    assert (opened.data["repository"], opened.data["number"], opened.data["branch"], opened.data["work_item"],
            opened.data["assignee"]) == ("shop/web", "7", "feat/basket", opened.data["work_item"], "Ann")
    assert opened.data["work_item"].startswith("PR-ITEM-")
    pr.status = "declined"
    await db.commit()
    pr.status = "open"
    await db.commit()
    assert len(await _events(db, workspace_id, trigger_octryx.PR_OPENED)) == 1
    pr.build_status, pr.raw_summary_json = "failed", {"host": {"head_commit": "abc123"}}
    await db.commit()
    [red] = await _events(db, workspace_id, trigger_octryx.CHECK_RED)
    assert (red.subject_kind, red.subject_id, red.dedupe_key, red.data["kind"], red.data["head"]) == (
        "check", pr.id, f"check:pr:{pr.id}:build:abc123", "build", "abc123")
    pr.build_status = "successful"
    await db.commit()
    pr.build_status = "failed"
    await db.commit()
    assert len(await _events(db, workspace_id, trigger_octryx.CHECK_RED)) == 1
    pr.build_status, pr.raw_summary_json = "successful", {"host": {"head_commit": "def456"}}
    await db.commit()
    pr.build_status = "failed"
    await db.commit()
    assert len(await _events(db, workspace_id, trigger_octryx.CHECK_RED)) == 2


@pytest.mark.asyncio
async def test_a_merged_pull_request_or_a_rolled_back_one_never_says_opened(db):
    admin, workspace_id = await _workspace(db)
    await _pull_request(db, workspace_id, admin, status="merged")
    await db.commit()
    await _pull_request(db, workspace_id, admin, pr_id="8")
    await db.flush()
    await db.rollback()
    assert await _events(db, workspace_id) == []


@pytest.mark.asyncio
async def test_a_red_pipeline_report_and_a_failed_gate_are_red_checks_of_the_run(db):
    from app.services.workflow_runs.gate_evaluation import _record_gate
    from app.services.workflow_runs.graph import FAILED, PASSED
    from app.services.workflow_runs.pipeline_report import _store_report

    admin, workspace_id = await _workspace(db)
    run = await _run(db, workspace_id, admin.id, current_node_id="pipeline")

    def report(green: bool, tree: str) -> None:
        _store_report(db, run, {"node_id": "pipeline"}, [], [], green=green, missing_proofs=[], bound={"tree": tree},
                      audit={}, flaky=[], again=[], style_errors=[], style_warnings=[], base_errors=[],
                      session_id="s-1")

    report(True, "tree-1")
    await db.commit()
    with running(run.id, db):
        report(False, "tree-1")
    await db.commit()
    report(False, "tree-1")
    await db.commit()
    [pipeline] = await _events(db, workspace_id, trigger_octryx.CHECK_RED)
    assert (pipeline.subject_id, pipeline.dedupe_key, pipeline.caused_by_run, pipeline.data["kind"]) == (
        run.id, f"check:run:{run.id}:pipeline:pipeline:tree-1", run.id, "pipeline")
    gate = SimpleNamespace(id="review_gate", title="Review gate")
    _record_gate(db, run, gate, "review", PASSED, [], [])
    await db.commit()
    _record_gate(db, run, gate, "review", FAILED, [], [])
    await db.commit()
    reds = await _events(db, workspace_id, trigger_octryx.CHECK_RED)
    assert [(event.data["kind"], event.data["name"]) for event in reds] == [
        ("pipeline", "Pipeline"), ("gate", "Review gate")]


@pytest.mark.asyncio
async def test_a_flow_bound_to_a_failed_run_starts_when_another_run_fails(
    client, db, tickets, scheduler,  # noqa: F811
):
    flow, _headers, workspace_id = await _flow_with_when(client, db, [{"type": trigger_octryx.RUN_FAILED}])
    admin = await admin_user(db)
    run = await _run(db, workspace_id, admin.id)
    run.status = "failed"
    await db.commit()
    assert await dispatch_pending(_factory(db), scheduler=scheduler) == 1
    [(task_id, started)] = scheduler.calls
    [event] = started["run_input"]["trigger"]["events"]
    assert (task_id, started["trigger_type"], event["type"], event["subject"]) == (
        flow["id"], "event", trigger_octryx.RUN_FAILED, {"kind": "run", "id": run.id})


@pytest.mark.asyncio
async def test_a_runs_failure_is_external_content_when_its_work_item_came_from_outside(db):
    admin, workspace_id = await _workspace(db)
    outside = WorkItem(source_type="servicenow", source_instance="sn", source_key=f"INC-{uuid.uuid4().hex[:6]}",
                       project_id=workspace_id, title="Printer down")
    inside = WorkItem(source_type="platform", source_instance="octryx", source_key=f"W-{uuid.uuid4().hex[:6]}",
                      project_id=workspace_id, title="Tidy the docs")
    db.add_all([outside, inside])
    await db.commit()
    for item in (outside, inside):
        run = await _run(db, workspace_id, admin.id, work_item_id=item.id)
        run.status, run.last_error = "failed", f"{item.title} broke"
        await db.commit()
    events = await _events(db, workspace_id, trigger_octryx.RUN_FAILED)
    assert [(event.data["error"], event.external) for event in events] == [
        ("Printer down broke", True), ("Tidy the docs broke", False)]


@pytest.mark.asyncio
async def test_a_run_that_ends_blocked_at_a_failed_step_has_failed(db):
    admin, workspace_id = await _workspace(db)
    blocked = await _run(db, workspace_id, admin.id)
    done = await _run(db, workspace_id, admin.id)
    blocked.status, blocked.outcome, blocked.current_node_id = "completed", "blocked", "stopped"
    done.status, done.outcome = "completed", "done"
    await db.commit()
    [event] = await _events(db, workspace_id, trigger_octryx.RUN_FAILED)
    assert (event.subject_id, event.dedupe_key, event.data["status"]) == (blocked.id, f"run:{blocked.id}:failed",
                                                                          "failed")
