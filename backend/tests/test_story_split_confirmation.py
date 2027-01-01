"""An unproven story is settled by a person, and settling it never hides that a split is unfinished."""

from __future__ import annotations

import pytest

from app.models.runtime.secure_work import WorkItem
from app.services.workflow_runs.actions import available_actions
from app.services.workflow_runs.platform import external_writes
from app.services.workflow_runs.platform.story_writes import STORY_SLOT
from app.services.workflow_runs.platform.write_confirmation import confirm_write
from app.services.workflow_runs.records import WorkflowRunError
from app.services.workflow_runs.teamwork import stories
from tests.phased_workflow_fixtures import admin_user
from tests.scripted_pool_support import scripted_pool  # noqa: F401 - fixture
from tests.test_story_split import _epic_run
from tests.test_story_split_successive_runs import (  # noqa: F401 - fixture
    A,
    B,
    C,
    _first,
    _interrupt,
    _next,
    _plan,
    _sent,
    fake,
)

pytestmark = [pytest.mark.asyncio, pytest.mark.usefixtures("scripted_pool")]
APPLIED, NOT_APPLIED = "confirm_write_applied", "confirm_write_not_applied"
UNCERTAIN = external_writes.UNCERTAIN_CODE


async def _offers(db, run):
    offered = await available_actions(db, run, access="write", user=await admin_user(db))
    return {item["key"]: item for item in offered if item["key"] in (APPLIED, NOT_APPLIED)}


async def _confirm(db, run, action, said):
    ref = (await _offers(db, run))[action]["input"]["default"].strip()
    await confirm_write(db, run, user=await admin_user(db), action=action, statement=f"{ref} {said}")
    await db.commit()


@pytest.mark.parametrize(("action", "said", "keys", "sent"), [
    (APPLIED, "PAY-77 seen under the epic", ["PAY-900", "PAY-77", "PAY-901"], [A, C]),
    (NOT_APPLIED, "no such story under the epic", ["PAY-900", "PAY-901", "PAY-902"], [A, B, C])])
@pytest.mark.parametrize("later", [False, True])
async def test_a_person_settles_a_story_and_the_split_finishes(  # noqa: PLR0913
        db, fake, monkeypatch, action, said, keys, sent, later):  # noqa: F811
    _epic, run = await _first(db, A, B, C)
    await _interrupt(db, monkeypatch, fake, run, B, "not_arrived")
    if later:
        run = await _next(db, run, A, B, C)
        assert (await stories.create_stories(db, run, {})).result["code"] == UNCERTAIN
    await _confirm(db, run, action, said)
    assert (await stories.create_stories(db, run, {})).ok
    assert run.context["stories"] == keys and _sent(fake) == sent
    assert await _offers(db, run) == {}


async def test_a_story_confirmed_in_the_ended_run_does_not_end_the_split(db, fake, monkeypatch):  # noqa: F811
    _epic, ended = await _first(db, A, B)
    await _interrupt(db, monkeypatch, fake, ended, B, "not_arrived")
    await _confirm(db, ended, NOT_APPLIED, "no such story under the epic")
    run = await _next(db, ended, A, B)
    assert (await stories.create_stories(db, run, {})).ok
    assert _sent(fake) == [A, B] and run.context["stories"] == ["PAY-900", "PAY-901"]


@pytest.mark.parametrize("how", ["refused", "pending"])
async def test_a_split_that_stopped_before_a_send_is_continued(db, fake, monkeypatch, how):  # noqa: F811
    _epic, ended = await _first(db, A, B)
    await _interrupt(db, monkeypatch, fake, ended, B, how)
    run = await _next(db, ended, A, B)
    outcome = await stories.create_stories(db, run, {})
    assert (outcome.result["status"], outcome.result["stories"]) == ("created", ["PAY-900", "PAY-901"])
    assert _sent(fake) == [A, B]


async def test_a_confirmed_story_does_not_hide_another_unproven_one(db, fake, monkeypatch):  # noqa: F811
    _epic, first = await _first(db, A, B, C)
    await _interrupt(db, monkeypatch, fake, first, A, "not_arrived")
    [(slot, intent)] = external_writes.writes(first).items()
    other = {**intent, "ref": "octryxother"}
    first.context = {**first.context, external_writes.WRITES_KEY: {slot: intent, f"{STORY_SLOT}other": other}}
    run = await _next(db, first, A, B, C)
    await _confirm(db, run, APPLIED, "PAY-77 seen under the epic")
    outcome = await stories.create_stories(db, run, {})
    assert outcome.result["code"] == UNCERTAIN and "octryxother" in outcome.reason and _sent(fake) == []


async def test_a_story_found_by_the_lookup_is_not_offered_again(db, fake, monkeypatch):  # noqa: F811
    _epic, first = await _first(db, A, B)
    await _interrupt(db, monkeypatch, fake, first, A)
    second = await _next(db, first, A, B)
    await _interrupt(db, monkeypatch, fake, second, B, "not_arrived")
    [ref] = [intent["ref"] for intent in external_writes.writes(second).values()]
    assert (await _offers(db, second))[APPLIED]["input"]["default"].strip() == ref
    third = await _next(db, second, A, B)
    assert (await stories.create_stories(db, third, {})).result["code"] == UNCERTAIN
    assert (await _offers(db, third))[APPLIED]["input"]["default"].strip() == ref


async def test_a_run_of_another_workflow_can_settle_the_story_it_waits_for(db, fake, monkeypatch):  # noqa: F811
    _epic, ended = await _first(db, A, B)
    await _interrupt(db, monkeypatch, fake, ended, A, "not_arrived")
    run = await _next(db, ended, A, B)
    run.workflow_key = "another"
    await db.commit()
    assert (await stories.create_stories(db, run, {})).result["code"] == UNCERTAIN
    await _confirm(db, run, NOT_APPLIED, "no such story under the epic")
    assert (await stories.create_stories(db, run, {})).ok and _sent(fake) == [A, B]


async def test_a_run_that_splits_nothing_is_not_offered_the_story(db, fake, monkeypatch):  # noqa: F811
    _epic, ended = await _first(db, A, B)
    await _interrupt(db, monkeypatch, fake, ended, A, "not_arrived")
    run = await _next(db, ended)
    run.context = {}
    await db.commit()
    assert await _offers(db, run) == {}


async def test_one_issue_never_answers_two_stories(db, fake, monkeypatch):  # noqa: F811
    epic, run = await _first(db, A, B)
    await _interrupt(db, monkeypatch, fake, run, B, "not_arrived")
    for taken in ("PAY-900", epic.source_key):
        with pytest.raises(WorkflowRunError) as refused:
            await _confirm(db, run, APPLIED, f"{taken} seen under the epic")
        assert refused.value.code == "issue_key_taken"


async def test_a_story_someone_added_by_hand_is_not_created_twice(db, fake, monkeypatch):  # noqa: F811
    epic, ended = await _first(db, A, B)
    await _interrupt(db, monkeypatch, fake, ended, B, "refused")
    db.add(WorkItem(source_type="jira", source_instance="cloud", source_key="PAY-50", title=B,
                    epic_key=epic.source_key, project_id=epic.project_id, work_state="intake"))
    run = await _next(db, ended, A, B)
    assert (await stories.create_stories(db, run, {})).ok
    assert run.context["stories"] == ["PAY-900", "PAY-50"] and _sent(fake) == [A]


async def test_an_unfinished_split_of_a_platform_epic_is_continued(db, monkeypatch):
    _admin, _project, epic, ended = await _epic_run(db, source_type="platform", key="OCX-90")
    ended.context, epic.issue_type = _plan(A, B), "epic"
    await db.commit()
    create = stories._platform_story

    async def stops_at_b(session, run, parent, story):
        if story["title"] == B:
            raise RuntimeError("interrupted")
        return await create(session, run, parent, story)

    with monkeypatch.context() as patch:
        patch.setattr(stories, "_platform_story", stops_at_b)
        with pytest.raises(RuntimeError):
            await stories.create_stories(db, ended, {})
    run = await _next(db, ended, A, B)
    outcome = await stories.create_stories(db, run, {})
    assert outcome.result["status"] == "created" and len(set(outcome.result["stories"])) == 2
    assert outcome.result["stories"][0] == ended.context[stories.PROGRESS_KEY]["created"][A]
