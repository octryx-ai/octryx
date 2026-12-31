"""Edits, submissions and reviews of one Knowledge Pack draft on PostgreSQL: each judges only what was committed."""

from __future__ import annotations

import pytest
from fastapi import HTTPException

from tests.alembic_model_parity_support import requires_postgres
from tests.services.knowledge.knowledge_pack_race_operations_support import (
    CONTENT,
    SEEDED_ITEM,
    publish,
    reject,
    save_item,
    seed_submittable_draft,
    submit,
)
from tests.services.knowledge.knowledge_pack_race_support import PackWorld, pack_lab, race

pytestmark = requires_postgres
ENDINGS = pytest.mark.parametrize("commit", [True, False], ids=["commit", "rollback"])
FIRST, SECOND = CONTENT + "First edit.", CONTENT + "Second edit."


@pytest.fixture(scope="module")
def lab(tmp_path_factory):
    with pack_lab("postgresql", tmp_path_factory.mktemp("pack-edits")) as opened:
        yield opened


@ENDINGS
def test_a_submission_judges_the_edit_it_waited_for(lab, commit):
    async def scenario(world: PackWorld) -> None:
        version_id = await seed_submittable_draft(world)
        # The new item has no evidence fact: a submission that counts it is blocked.
        edit = save_item(world.owner, version_id, key="unproven")
        _, (answer,) = await race(world, edit, submit(world.owner, version_id), commit=commit)

        assert answer["item_count"] == (2 if commit else 1)
        assert any("unproven" in blocker for blocker in answer["blockers"]) is commit
        status = "draft" if commit else "pending_review"
        assert await world.versions() == [(1, status, world.owner)]

    lab.run(scenario)


@ENDINGS
def test_an_edit_waiting_for_a_submission_never_changes_submitted_content(lab, commit):
    async def scenario(world: PackWorld) -> None:
        version_id = await seed_submittable_draft(world)
        held, (answer,) = await race(
            world, submit(world.owner, version_id), save_item(world.owner, version_id, content=SECOND), commit=commit
        )

        assert held["status"] == "pending_review"
        if commit:
            assert answer.reason == "pack_version_not_editable"
        else:
            assert answer["updated"] is True
        assert await world.items() == {SEEDED_ITEM: CONTENT if commit else SECOND}
        assert await world.versions() == [(1, "pending_review" if commit else "draft", world.owner)]

    lab.run(scenario)


@ENDINGS
def test_two_edits_of_one_new_item_store_it_once(lab, commit):
    async def scenario(world: PackWorld) -> None:
        version_id = await seed_submittable_draft(world)
        held, (answer,) = await race(
            world,
            save_item(world.owner, version_id, key="shared", content=FIRST),
            save_item(world.owner, version_id, key="shared", content=SECOND),
            commit=commit,
        )

        assert answer["updated"] is commit
        assert (answer["item_id"] == held["item_id"]) is commit
        assert await world.items() == {SEEDED_ITEM: CONTENT, "shared": SECOND}

    lab.run(scenario)


@ENDINGS
def test_edits_of_different_items_lose_no_committed_one(lab, commit):
    async def scenario(world: PackWorld) -> None:
        version_id = await seed_submittable_draft(world)
        await race(
            world,
            save_item(world.owner, version_id, key="first", content=FIRST),
            save_item(world.owner, version_id, key="second", content=SECOND),
            commit=commit,
        )

        expected = {SEEDED_ITEM: CONTENT, "second": SECOND}
        assert await world.items() == (expected | {"first": FIRST} if commit else expected)

    lab.run(scenario)


@ENDINGS
def test_a_draft_is_submitted_once(lab, commit):
    async def scenario(world: PackWorld) -> None:
        version_id = await seed_submittable_draft(world)
        request = submit(world.owner, version_id)
        _, answers = await race(world, request, request, request, commit=commit)

        submitted = [answer for answer in answers if isinstance(answer, dict)]
        refused = [answer.reason for answer in answers if not isinstance(answer, dict)]
        assert len(submitted) == (0 if commit else 1)
        assert refused == ["pack_version_not_editable"] * (2 if commit else 1)
        assert await world.versions() == [(1, "pending_review", world.owner)]

    lab.run(scenario)


@ENDINGS
def test_a_publication_needs_the_committed_submission(lab, commit):
    async def scenario(world: PackWorld) -> None:
        version_id = await seed_submittable_draft(world)
        _, (answer,) = await race(
            world, submit(world.owner, version_id), publish(world.admin, version_id), commit=commit
        )

        if commit:
            assert [item["content"] for item in answer["items"]] == [CONTENT]
        else:
            assert isinstance(answer, HTTPException) and answer.status_code == 400
        assert await world.versions() == [(1, "published" if commit else "draft", world.owner)]

    lab.run(scenario)


def test_a_publication_and_a_rejection_of_one_submission_decide_once(lab):
    async def scenario(world: PackWorld) -> None:
        version_id = await seed_submittable_draft(world)
        _, answers = await race(
            world,
            submit(world.owner, version_id),
            publish(world.admin, version_id),
            reject(world.admin, version_id),
            commit=True,
        )

        # Which of the two waiting decisions comes first is PostgreSQL's choice; the loser is refused either way.
        decided = [answer["status"] for answer in answers if isinstance(answer, dict)]
        refused = [answer.status_code for answer in answers if isinstance(answer, HTTPException)]
        assert len(decided) == 1 and refused == [400]
        assert await world.versions() == [(1, decided[0], world.owner)]

    lab.run(scenario)
