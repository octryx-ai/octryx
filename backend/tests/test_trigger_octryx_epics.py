from __future__ import annotations

import uuid
from datetime import timedelta

import pytest

from app.models import Session
from app.models.runtime.secure_work import WorkItem, WorkPullRequest
from app.models.session.session_collaboration import SessionHandover
from app.services.flows import trigger_octryx
from app.services.flows.trigger_octryx_pool import sweep
from app.time_utils import utc_now
from tests.test_trigger_octryx import _events, _workspace


def _item(workspace_id: str, key: str, **columns) -> WorkItem:
    return WorkItem(source_type="platform", source_instance="octryx", source_key=key, project_id=workspace_id,
                    **{"title": key, "work_state": "development", **columns})


async def _epic(db, workspace_id: str, stories: int) -> tuple[WorkItem, list[WorkItem]]:
    tag = uuid.uuid4().hex[:6].upper()
    epic = _item(workspace_id, f"EP-{tag}", title="Checkout revamp", issue_type="epic")
    children = [_item(workspace_id, f"EP-{tag}-S{index}", epic_key=f"EP-{tag}") for index in range(stories)]
    db.add_all([epic, *children])
    await db.commit()
    return epic, children


@pytest.mark.asyncio
async def test_an_epic_is_done_once_when_its_last_story_is_and_again_after_a_reopen(db):
    _admin, workspace_id = await _workspace(db)
    epic, (first, second) = await _epic(db, workspace_id, 2)
    first.work_state = "done"
    await db.commit()
    assert await _events(db, workspace_id, trigger_octryx.EPIC_DONE) == []
    second.work_state = "done"
    await db.commit()
    [done] = await _events(db, workspace_id, trigger_octryx.EPIC_DONE)
    assert (done.subject_kind, done.subject_id, done.data["title"], done.data["children"]["done"],
            done.data["status"]) == ("work_item", epic.id, "Checkout revamp", 2, "2 of 2 stories done")
    assert done.dedupe_key.startswith(f"epic:{epic.id}:done:")
    second.work_state = "rejected"
    await db.commit()
    second.work_state = "development"
    await db.commit()
    assert len(await _events(db, workspace_id, trigger_octryx.EPIC_DONE)) == 1
    second.work_state = "done"
    await db.commit()
    assert len(await _events(db, workspace_id, trigger_octryx.EPIC_DONE)) == 2


@pytest.mark.asyncio
async def test_a_merged_pull_request_completes_its_epic_and_a_rolled_back_merge_does_not(db):
    admin, workspace_id = await _workspace(db)
    _epic_row, [story] = await _epic(db, workspace_id, 1)
    pr = WorkPullRequest(work_item_id=story.id, scope_key=workspace_id, created_by=admin.id, provider="bitbucket",
                         repository_slug="shop/web", pr_id="9", pr_url="https://scm.test/pr/9", status="open")
    db.add(pr)
    await db.commit()
    pr_id = pr.id
    pr.status = "merged"
    await db.flush()
    await db.rollback()
    assert await _events(db, workspace_id, trigger_octryx.EPIC_DONE) == []
    pr = await db.get(WorkPullRequest, pr_id)
    pr.status = "merged"
    await db.commit()
    assert len(await _events(db, workspace_id, trigger_octryx.EPIC_DONE)) == 1


@pytest.mark.asyncio
async def test_a_pool_entry_nobody_took_is_stalled_once_and_a_taken_or_fresh_one_never(db):
    admin, workspace_id = await _workspace(db)
    session = Session(id=str(uuid.uuid4()), user_id=admin.id, project_id=workspace_id, origin="chat",
                      metadata_={"title": "Fix the basket"})
    db.add(session)
    await db.flush()
    stalled = SessionHandover(session_id=session.id, from_user_id=admin.id, status="pending",
                              needs={"engine": "codex", "profile": "governed"},
                              created_at=utc_now() - timedelta(hours=3))
    taken = SessionHandover(session_id=session.id, from_user_id=admin.id, status="accepted",
                            created_at=utc_now() - timedelta(hours=3))
    fresh = SessionHandover(session_id=session.id, from_user_id=admin.id, status="pending",
                            created_at=utc_now() - timedelta(minutes=10))
    db.add_all([stalled, taken, fresh])
    await db.commit()
    from app.services.problems import alerts

    assert (await alerts.sweep(db, stalled_pool=sweep))["stalled_pool"] == 1
    await db.commit()
    assert await sweep(db) == 0
    await db.commit()
    [event] = await _events(db, workspace_id, trigger_octryx.POOL_STALLED)
    assert (event.subject_kind, event.subject_id, event.dedupe_key, event.data["title"], event.data["engine"],
            event.data["link"]) == ("handover", stalled.id, f"handover:{stalled.id}:stalled", "Fix the basket",
                                    "codex", f"/chat?session_id={session.id}")


@pytest.mark.asyncio
async def test_an_entry_whose_run_ended_is_never_stalled_and_a_stalled_one_dates_from_its_wait(db):
    from app.models import WorkflowRun
    from app.services.workflow_runs.sources.octryx import STALLED_MINUTES

    admin, workspace_id = await _workspace(db)
    session = Session(id=str(uuid.uuid4()), user_id=admin.id, project_id=workspace_id, origin="chat")
    ended = WorkflowRun(project_id=workspace_id, workflow_kind="phased", workflow_key="deploy-check",
                        requested_by=admin.id, status="completed")
    db.add_all([session, ended])
    await db.flush()
    waited = utc_now() - timedelta(hours=3)
    closed = SessionHandover(session_id=session.id, from_user_id=admin.id, status="pending", run_id=ended.id,
                             created_at=waited - timedelta(minutes=1))
    stalled = SessionHandover(session_id=session.id, from_user_id=admin.id, status="pending", created_at=waited)
    db.add_all([closed, stalled])
    await db.commit()
    assert await sweep(db) == 1
    await db.commit()
    [event] = await _events(db, workspace_id, trigger_octryx.POOL_STALLED)
    assert (event.subject_id, event.occurred_at) == (stalled.id, waited + timedelta(minutes=STALLED_MINUTES))


@pytest.mark.asyncio
async def test_a_failing_stalled_sweep_leaves_the_problem_alert_tick_whole(db, monkeypatch):
    from app.services.flows import trigger_octryx_pool
    from app.services.problems import alerts

    async def broken(_db, **_kwargs):
        raise RuntimeError("sweep broke")

    monkeypatch.setattr(trigger_octryx_pool, "sweep", broken)
    assert (await alerts.sweep(db, stalled_pool=trigger_octryx_pool.sweep))["stalled_pool"] == 0


@pytest.mark.asyncio
async def test_an_epic_from_outside_the_company_is_external_content(db):
    _admin, workspace_id = await _workspace(db)
    tag = uuid.uuid4().hex[:6].upper()
    epic = WorkItem(source_type="servicenow", source_instance="sn", source_key=f"EP-{tag}", project_id=workspace_id,
                    title="Customer portal", issue_type="epic", work_state="development")
    story = _item(workspace_id, f"EP-{tag}-S0", epic_key=f"EP-{tag}")
    db.add_all([epic, story])
    await db.commit()
    story.work_state = "done"
    await db.commit()
    [event] = await _events(db, workspace_id, trigger_octryx.EPIC_DONE)
    assert event.external is True
