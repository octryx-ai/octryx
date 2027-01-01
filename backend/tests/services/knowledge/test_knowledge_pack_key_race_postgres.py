"""Requests competing for one Knowledge Pack key on PostgreSQL: one pack, gapless versions, and no foreign takeover."""

from __future__ import annotations

import pytest

from tests.alembic_model_parity_support import requires_postgres
from tests.services.knowledge.knowledge_pack_race_operations_support import JAVA, open_draft
from tests.services.knowledge.knowledge_pack_race_support import PackWorld, pack_lab, race

pytestmark = requires_postgres
ENDINGS = pytest.mark.parametrize("commit", [True, False], ids=["commit", "rollback"])


@pytest.fixture(scope="module")
def lab(tmp_path_factory):
    with pack_lab("postgresql", tmp_path_factory.mktemp("pack-keys")) as opened:
        yield opened


@ENDINGS
def test_identical_requests_of_one_owner_share_one_draft(lab, commit):
    async def scenario(world: PackWorld) -> None:
        request = open_draft(world.owner, **JAVA)
        first, answers = await race(world, request, request, request, request, commit=commit)

        assert len({answer["pack_version_id"] for answer in answers}) == 1
        assert (answers[0]["pack_version_id"] == first["pack_version_id"]) is commit
        # After a rollback one waiting request creates the draft, the other two reuse it.
        assert sum("reused_existing_draft" not in answer for answer in answers) == (0 if commit else 1)
        assert await world.packs() == [(answers[0]["pack_id"], world.owner)]
        assert await world.versions() == [(1, "draft", world.owner)]

    lab.run(scenario)


@ENDINGS
def test_different_targets_under_one_new_key_are_numbered_without_gap_or_duplicate(lab, commit):
    async def scenario(world: PackWorld) -> None:
        first, *rivals = [
            open_draft(world.owner, target_versions={"library": str(number)}) for number in range(1, 5)
        ]
        held, answers = await race(world, first, *rivals, commit=commit)

        assert {answer["pack_key"] for answer in answers} == {held["pack_key"]}
        numbers = [2, 3, 4] if commit else [1, 2, 3]
        assert sorted(answer["version"] for answer in answers) == numbers
        assert len(await world.packs()) == 1
        assert [number for number, _, _ in await world.versions()] == ([1, *numbers] if commit else numbers)

    lab.run(scenario)


@ENDINGS
def test_an_existing_pack_hands_out_the_next_number_only_after_the_open_transaction(lab, commit):
    async def scenario(world: PackWorld) -> None:
        await world.commit(open_draft(world.owner, target_versions={"library": "1"}))
        held, (answer,) = await race(
            world,
            open_draft(world.owner, target_versions={"library": "2"}),
            open_draft(world.owner, target_versions={"library": "3"}),
            commit=commit,
        )

        assert held["version"] == 2
        assert answer["version"] == (3 if commit else 2)
        assert [number for number, _, _ in await world.versions()] == ([1, 2, 3] if commit else [1, 2])

    lab.run(scenario)


@ENDINGS
def test_a_stranger_gets_the_key_only_if_the_first_request_rolls_back(lab, commit):
    async def scenario(world: PackWorld) -> None:
        _, (answer,) = await race(
            world, open_draft(world.owner, **JAVA), open_draft(world.other, **JAVA), commit=commit
        )

        if commit:
            assert answer.reason == "pack_not_owned"
        else:
            assert answer["version"] == 1
        winner = world.owner if commit else world.other
        assert [creator for _, creator in await world.packs()] == [winner]
        assert await world.versions() == [(1, "draft", winner)]

    lab.run(scenario)


def test_an_admin_losing_the_key_adds_a_version_and_leaves_the_owner(lab):
    async def scenario(world: PackWorld) -> None:
        held, (answer,) = await race(
            world, open_draft(world.owner, **JAVA), open_draft(world.admin, **JAVA), commit=True
        )

        assert "reused_existing_draft" not in answer
        assert await world.packs() == [(held["pack_id"], world.owner)]
        assert await world.versions() == [(1, "draft", world.owner), (2, "draft", world.admin)]

    lab.run(scenario)
