"""A new run on an epic never repeats the story creations an ended run left unconfirmed."""

from __future__ import annotations

import asyncio
from datetime import timedelta

import pytest
from sqlalchemy import select

from app.models import WorkflowRun
from app.models.runtime.secure_work import WorkItem
from app.services.workflow_runs.platform import dispatch as dispatch_module
from app.services.workflow_runs.platform import external_writes
from app.services.workflow_runs.teamwork import stories
from tests.scripted_pool_support import scripted_pool  # noqa: F401 - fixture
from tests.test_story_split import _epic_run, _story
from tests.test_workflow_run_jira_write_recovery import FakeJira

pytestmark = [pytest.mark.asyncio, pytest.mark.usefixtures("scripted_pool")]
A, B, C = "Shell", "Search", "Basket"


@pytest.fixture
def fake(monkeypatch):
    fake = FakeJira(monkeypatch)
    for module in (stories, dispatch_module):
        monkeypatch.setattr(module, "dispatch_tool", fake.dispatch)
    return fake


def _plan(*titles):
    return {"outputs": {"story_plan": {"record": {"stories": [_story(title) for title in titles]}}}}


async def _first(db, *titles):
    _admin, _project, epic, run = await _epic_run(db)
    run.context = _plan(*titles)
    await db.commit()
    return epic, run


async def _next(db, ended, *titles):
    ended.status = "stopped"
    run = WorkflowRun(project_id=ended.project_id, work_item_id=ended.work_item_id, workflow_kind="phased",
                      workflow_key=ended.workflow_key, title="Again", requested_by=ended.requested_by,
                      status="running", context=_plan(*titles), created_at=ended.created_at + timedelta(minutes=1))
    db.add(run)
    await db.commit()
    return run


def _fail_at(fake, title, how):
    dispatch = fake.dispatch

    async def failing(db, run, tool, arguments, *, capability_class):
        if arguments.get("summary") == title:
            fake.fail = how
        return await dispatch(db, run, tool, arguments, capability_class=capability_class)

    return failing


async def _interrupt(db, monkeypatch, fake, run, title, how="lost"):
    with monkeypatch.context() as patch:
        patch.setattr(stories, "dispatch_tool", _fail_at(fake, title, how))
        if how == "crash":
            with pytest.raises(asyncio.CancelledError):
                await stories.create_stories(db, run, {})
            await db.rollback()
            await db.refresh(run)
        else:
            assert not (await stories.create_stories(db, run, {})).ok


def _sent(fake):
    return [sent["summary"] for _key, sent in fake.issues]


@pytest.mark.parametrize("how", ["lost", "crash"])
@pytest.mark.parametrize("at", [A, B])
async def test_a_new_run_adopts_the_unconfirmed_story_and_creates_only_the_rest(db, fake, monkeypatch, at, how):
    epic, ended = await _first(db, A, B, C)
    await _interrupt(db, monkeypatch, fake, ended, at, how)
    run = await _next(db, ended, A, B, C)
    outcome = await stories.create_stories(db, run, {})
    assert outcome.ok and _sent(fake) == [A, B, C]
    assert run.context["stories"] == ["PAY-900", "PAY-901", "PAY-902"]
    items = (await db.execute(select(WorkItem.source_key, WorkItem.title).where(
        WorkItem.epic_key == epic.source_key).order_by(WorkItem.source_key))).all()
    assert [tuple(item) for item in items] == [("PAY-900", A), ("PAY-901", B), ("PAY-902", C)]


@pytest.mark.parametrize("titles", [(A, B), ("Other", "Words")])
async def test_an_unproven_story_blocks_every_creation(db, fake, monkeypatch, titles):
    _epic, ended = await _first(db, A, B)
    await _interrupt(db, monkeypatch, fake, ended, A, "not_arrived")
    run = await _next(db, ended, *titles)
    for search_fails in (False, True):
        fake.search_fails = search_fails
        outcome = await stories.create_stories(db, run, {})
        assert outcome.result["code"] == external_writes.UNCERTAIN_CODE and fake.issues == []
    assert "stories" not in run.context


async def test_children_do_not_hide_an_unproven_story(db, fake, monkeypatch):
    _epic, ended = await _first(db, A, B)
    await _interrupt(db, monkeypatch, fake, ended, B, "not_arrived")
    run = await _next(db, ended, A, B)
    assert (await stories.create_stories(db, run, {})).result["code"] == external_writes.UNCERTAIN_CODE
    assert "stories" not in run.context and _sent(fake) == [A]


async def test_a_plan_without_the_found_story_is_refused_by_name(db, fake, monkeypatch):
    _epic, ended = await _first(db, A, B)
    await _interrupt(db, monkeypatch, fake, ended, A)
    run = await _next(db, ended, "Other", B)
    outcome = await stories.create_stories(db, run, {})
    assert not outcome.ok and f"PAY-900 '{A}'" in outcome.reason and _sent(fake) == [A]


async def test_another_plan_order_keeps_each_story_its_own_key(db, fake, monkeypatch):
    _epic, ended = await _first(db, A, B)
    await _interrupt(db, monkeypatch, fake, ended, B)
    run = await _next(db, ended, C, B.upper(), A)
    await _interrupt(db, monkeypatch, fake, run, C)  # the adopted stories survive the new run's own lost reply
    assert (await stories.create_stories(db, run, {})).ok
    assert _sent(fake) == [A, B, C] and run.context["stories"] == ["PAY-902", "PAY-901", "PAY-900"]


async def test_a_confirmed_receipt_is_adopted_without_a_lookup(db, fake, monkeypatch):
    _epic, ended = await _first(db, A, B)
    await _interrupt(db, monkeypatch, fake, ended, A)
    slot = next(iter(external_writes.writes(ended)))
    external_writes.confirm(ended, slot, receipt={"ticket_id": "PAY-900"})
    run = await _next(db, ended, A, B)
    assert (await stories.create_stories(db, run, {})).ok
    assert _sent(fake) == [A, B] and fake.searches == []


async def test_a_third_run_knows_the_stories_of_both_earlier_runs(db, fake, monkeypatch):
    _epic, first = await _first(db, A, B, C)
    await _interrupt(db, monkeypatch, fake, first, A)
    second = await _next(db, first, A, B, C)
    await _interrupt(db, monkeypatch, fake, second, C, "refused")
    third = await _next(db, second, A, B, C)
    assert (await stories.create_stories(db, third, {})).ok
    assert _sent(fake) == [A, B, C] and third.context["stories"] == ["PAY-900", "PAY-901", "PAY-902"]


async def test_a_finished_split_is_adopted_whatever_the_new_plan_says(db, fake, monkeypatch):
    _epic, first = await _first(db, A, B)
    await _interrupt(db, monkeypatch, fake, first, A)
    second = await _next(db, first, A, B)
    assert (await stories.create_stories(db, second, {})).ok
    third = await _next(db, second, "Other")
    outcome = await stories.create_stories(db, third, {})
    assert (outcome.result["status"], outcome.result["stories"]) == ("adopted", ["PAY-900", "PAY-901"])
    assert _sent(fake) == [A, B]
