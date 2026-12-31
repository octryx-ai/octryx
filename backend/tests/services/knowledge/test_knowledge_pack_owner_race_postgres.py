"""Owners, strangers and admins at one Knowledge Pack on PostgreSQL: a waiting request is judged by the pack it finds."""

from __future__ import annotations

import pytest

from app.services.engineering_knowledge.pack_access import PackAccessError
from tests.alembic_model_parity_support import requires_postgres
from tests.services.knowledge.knowledge_pack_race_operations_support import (
    CONTENT,
    JAVA,
    SEEDED_ITEM,
    change_pack,
    open_draft,
    save_item,
    seed_submittable_draft,
    submit,
)
from tests.services.knowledge.knowledge_pack_race_support import PackWorld, held, pack_lab, race

pytestmark = requires_postgres
ENDINGS = pytest.mark.parametrize("commit", [True, False], ids=["commit", "rollback"])
PACK_CHANGES = pytest.mark.parametrize("change, reason", [
    ("transferred", "pack_not_owned"), ("deactivated", "pack_not_active"),
])
EDITED = CONTENT + "Edited."


@pytest.fixture(scope="module")
def lab(tmp_path_factory):
    with pack_lab("postgresql", tmp_path_factory.mktemp("pack-owners")) as opened:
        yield opened


def _pack_change(world: PackWorld, change: str):
    return change_pack(created_by_user_id=world.other) if change == "transferred" else change_pack(is_active=False)


@ENDINGS
def test_an_admin_edit_waits_for_the_owners_submission(lab, commit):
    async def scenario(world: PackWorld) -> None:
        version_id = await seed_submittable_draft(world)
        _, (answer,) = await race(
            world, submit(world.owner, version_id), save_item(world.admin, version_id, content=EDITED), commit=commit
        )

        if commit:
            assert answer.reason == "pack_version_not_editable"
        else:
            assert answer["updated"] is True
        assert await world.items() == {SEEDED_ITEM: CONTENT if commit else EDITED}
        assert await world.versions() == [(1, "pending_review" if commit else "draft", world.owner)]

    lab.run(scenario)


@pytest.mark.parametrize("request_kind", ["edit", "submit"])
def test_a_stranger_is_refused_while_the_owner_holds_the_draft(lab, request_kind):
    async def scenario(world: PackWorld) -> None:
        version_id = await seed_submittable_draft(world)
        foreign = (
            save_item(world.other, version_id, content=EDITED) if request_kind == "edit"
            else submit(world.other, version_id)
        )
        async with held(world, save_item(world.owner, version_id, key="own")) as (holder, _):
            # The owner's transaction is still open: an answer here did not wait for its lock.
            with pytest.raises(PackAccessError) as refused:
                await world.commit(foreign)
            await holder.commit()

        assert refused.value.reason == "pack_version_not_found"
        assert await world.items() == {SEEDED_ITEM: CONTENT, "own": CONTENT}
        assert await world.versions() == [(1, "draft", world.owner)]

    lab.run(scenario)


@ENDINGS
@PACK_CHANGES
def test_a_new_version_is_judged_by_the_pack_change_it_waited_for(lab, change, reason, commit):
    async def scenario(world: PackWorld) -> None:
        await world.commit(open_draft(world.owner, target_versions={"library": "1"}))
        _, (answer,) = await race(
            world, _pack_change(world, change), open_draft(world.owner, target_versions={"library": "2"}),
            commit=commit,
        )

        if commit:
            assert answer.reason == reason
        else:
            assert answer["version"] == 2
        assert len(await world.versions()) == (1 if commit else 2)

    lab.run(scenario)


@PACK_CHANGES
def test_a_waiting_edit_is_judged_by_a_pack_change_committed_meanwhile(lab, change, reason):
    async def scenario(world: PackWorld) -> None:
        version_id = await seed_submittable_draft(world)
        _, (answer,) = await race(
            world,
            save_item(world.admin, version_id, key="held"),
            save_item(world.owner, version_id, content=EDITED),
            commit=False,
            meanwhile=_pack_change(world, change),
        )

        assert answer.reason == reason
        assert await world.items() == {SEEDED_ITEM: CONTENT}

    lab.run(scenario)


def test_a_former_owner_cannot_reopen_a_transferred_draft(lab):
    async def scenario(world: PackWorld) -> None:
        await world.commit(open_draft(world.owner, **JAVA))
        _, answers = await race(
            world,
            _pack_change(world, "transferred"),
            open_draft(world.owner, **JAVA),
            open_draft(world.other, **JAVA),
            commit=True,
        )

        former, current = answers
        assert former.reason == "pack_not_owned"
        assert (current["version"], "reused_existing_draft" in current) == (2, False)
        assert [creator for _, creator in await world.packs()] == [world.other]

    lab.run(scenario)
