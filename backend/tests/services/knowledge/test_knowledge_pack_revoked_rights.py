"""A Knowledge Pack change needs a right that still exists once it holds its lock: account, admin right, Workspace."""

from __future__ import annotations

import uuid

import pytest
from fastapi import HTTPException
from sqlalchemy import delete, update

from app.models import EngineeringKnowledgePackVersion, Project, User, UserRole
from app.services.engineering_knowledge.pack_access import PackAccessError, resolve_pack_actor
from app.services.engineering_knowledge.pack_draft_items import PackItemInput, save_pack_item
from app.services.engineering_knowledge.pack_drafts import PackDraftRequest, open_pack_draft
from app.services.engineering_knowledge.pack_submission import submit_pack_draft
from tests.alembic_model_parity_support import DIALECTS, requires_postgres
from tests.services.knowledge.knowledge_pack_race_operations_support import (
    CONTENT,
    JAVA,
    SEEDED_ITEM,
    open_draft,
    publish,
    reject,
    save_item,
    seed_submittable_draft,
    submit,
)
from tests.services.knowledge.knowledge_pack_race_support import Operation, PackWorld, pack_lab, race

EDITED = CONTENT + "Edited."
REVOKED = pytest.mark.parametrize("revoked", ["admin_role", "account"])


@pytest.fixture(scope="module", params=DIALECTS)
def lab(request, tmp_path_factory):
    with pack_lab(request.param, tmp_path_factory.mktemp("pack-rights")) as opened:
        yield opened


@pytest.fixture(scope="module")
def postgres_lab(tmp_path_factory):
    with pack_lab("postgresql", tmp_path_factory.mktemp("pack-rights-waiting")) as opened:
        yield opened


def _revoke(person: str, revoked: str) -> Operation:
    async def operation(db) -> None:
        if revoked == "admin_role":
            await db.execute(delete(UserRole).where(UserRole.user_id == person))
        else:
            await db.execute(update(User).where(User.id == person).values(is_active=False))

    return operation


async def _edit(db, actor, version_id):
    entry = PackItemInput(item_key=SEEDED_ITEM, title="Guidance", content=EDITED)
    return await save_pack_item(db, actor, identifier=version_id, entry=entry)


async def _submit(db, actor, version_id):
    return await submit_pack_draft(db, actor, identifier=version_id, minimum_items=1)


async def _open_again(db, actor, _version_id):
    return await open_pack_draft(db, actor, PackDraftRequest(pack_name="Race pack", stack_key="java", **JAVA))


async def _open_new(db, actor, _version_id):
    return await open_pack_draft(db, actor, PackDraftRequest(pack_name="Another pack", stack_key="java"))


async def _refused_with_a_stale_actor(world: PackWorld, person: str, change, version_id: str, revoke: Operation) -> str:
    # The actor is resolved, then the right goes: the order a lock wait produces, without needing one.
    async with world.sessions() as db:
        actor = await resolve_pack_actor(db, person)
        await world.commit(revoke)
        with pytest.raises(PackAccessError) as refused:
            await change(db, actor, version_id)
        await db.commit()
    return refused.value.reason


@pytest.mark.parametrize("change", [_edit, _submit, _open_again, _open_new])
def test_a_deactivated_owner_changes_nothing(lab, change):
    async def scenario(world: PackWorld) -> None:
        version_id = await seed_submittable_draft(world)
        revoke = _revoke(world.owner, "account")
        reason = await _refused_with_a_stale_actor(world, world.owner, change, version_id, revoke)

        assert reason == "identity_not_verified"
        assert await world.items() == {SEEDED_ITEM: CONTENT}
        assert await world.versions() == [(1, "draft", world.owner)]
        assert len(await world.packs()) == 1

    lab.run(scenario)


@pytest.mark.parametrize("change, reason", [
    (_edit, "pack_version_not_found"), (_submit, "pack_version_not_found"), (_open_again, "pack_not_owned"),
])
def test_a_former_admin_changes_no_foreign_pack(lab, change, reason):
    async def scenario(world: PackWorld) -> None:
        version_id = await seed_submittable_draft(world)
        revoke = _revoke(world.admin, "admin_role")
        assert await _refused_with_a_stale_actor(world, world.admin, change, version_id, revoke) == reason
        assert await world.items() == {SEEDED_ITEM: CONTENT}
        assert await world.versions() == [(1, "draft", world.owner)]

    lab.run(scenario)


def test_an_admin_loses_a_draft_whose_workspace_became_private(lab):
    async def scenario(world: PackWorld) -> None:
        version_id = await seed_submittable_draft(world)
        workspace = str(uuid.uuid4())

        async def bind(db) -> None:
            db.add(Project(id=workspace, name="Pack Workspace", owner_user_id=world.owner))
            await db.flush()
            await db.execute(update(EngineeringKnowledgePackVersion).values(origin_workspace_id=workspace))

        async def make_private(db) -> None:
            await db.execute(update(Project).where(Project.id == workspace).values(access_mode="private"))

        await world.commit(bind)
        reason = await _refused_with_a_stale_actor(world, world.admin, _edit, version_id, make_private)
        assert reason == "pack_version_not_found"
        assert await world.items() == {SEEDED_ITEM: CONTENT}

    lab.run(scenario)


@REVOKED
@pytest.mark.parametrize("decision", [publish, reject])
def test_a_former_reviewer_decides_nothing(lab, decision, revoked):
    async def scenario(world: PackWorld) -> None:
        version_id = await seed_submittable_draft(world)
        submitted = await world.commit(submit(world.owner, version_id))
        assert submitted["status"] == "pending_review", submitted
        await world.commit(_revoke(world.admin, revoked))

        with pytest.raises(HTTPException) as refused:
            await world.commit(decision(world.admin, version_id))
        assert refused.value.status_code == 403
        assert await world.versions() == [(1, "pending_review", world.owner)]

    lab.run(scenario)


@requires_postgres
@REVOKED
@pytest.mark.parametrize("request_kind", ["edit", "submit", "open"])
def test_a_request_waiting_for_a_lock_loses_a_right_revoked_meanwhile(postgres_lab, request_kind, revoked):
    async def scenario(world: PackWorld) -> None:
        version_id = await seed_submittable_draft(world)
        person, holder = (world.admin, world.owner) if revoked == "admin_role" else (world.owner, world.admin)
        waiting = {
            "edit": save_item(person, version_id, content=EDITED),
            "submit": submit(person, version_id),
            "open": open_draft(person, **JAVA),
        }[request_kind]
        # The open request waits for the pack row, the others for the version row.
        first = open_draft(holder, **JAVA) if request_kind == "open" else save_item(holder, version_id, key="held")
        _, (answer,) = await race(world, first, waiting, commit=False, meanwhile=_revoke(person, revoked))

        former_admin = "pack_not_owned" if request_kind == "open" else "pack_version_not_found"
        assert isinstance(answer, PackAccessError), answer
        assert answer.reason == (former_admin if revoked == "admin_role" else "identity_not_verified")
        assert await world.items() == {SEEDED_ITEM: CONTENT}
        assert await world.versions() == [(1, "draft", world.owner)]

    postgres_lab.run(scenario)


@requires_postgres
@REVOKED
def test_a_reviewer_waiting_for_the_submission_needs_the_right_afterwards(postgres_lab, revoked):
    async def scenario(world: PackWorld) -> None:
        version_id = await seed_submittable_draft(world)
        _, (answer,) = await race(
            world, submit(world.owner, version_id), publish(world.admin, version_id), commit=True,
            meanwhile=_revoke(world.admin, revoked),
        )

        assert isinstance(answer, HTTPException) and answer.status_code == 403
        assert await world.versions() == [(1, "pending_review", world.owner)]

    postgres_lab.run(scenario)


@requires_postgres
def test_a_new_key_waiting_for_a_parallel_insert_needs_an_active_account(postgres_lab):
    async def scenario(world: PackWorld) -> None:
        _, (answer,) = await race(
            world, open_draft(world.other, **JAVA), open_draft(world.owner, **JAVA), commit=False,
            meanwhile=_revoke(world.owner, "account"),
        )

        assert isinstance(answer, PackAccessError) and answer.reason == "identity_not_verified"
        assert await world.packs() == []

    postgres_lab.run(scenario)
