"""A revision counts for one stored entry only: an entry removed and added again starts at revision one under a new id,
so a writer that read the former entry gets a conflict instead of changing the new one."""

from __future__ import annotations

import pytest

from app.services.integration_catalog.store import RevisionConflict, entries, remove, save
from tests.agent_definition_revision_fixtures import make_project, make_user

KEY = "octryx.conflict-markers"
UNKNOWN_ID = "00000000-0000-4000-8000-000000000000"


async def _save(db, workspace_id: str, actor_id: str, *, enabled: bool = True, revision: int = 0,
                entry_id: object = None):
    return await save(db, workspace_id, KEY, enabled=enabled, manifest_digest="a" * 64, version="1.0.0", settings={},
                      permissions=[], capabilities=["review.check"],
                      expected_revision=revision, expected_id=entry_id, actor_id=actor_id)


async def _state(db, workspace_id: str) -> list[tuple]:
    return [(row.id, row.enabled, row.revision) for row in await entries(db, workspace_id)]


@pytest.fixture
async def target(db) -> tuple[str, str]:
    return (await make_project(db)).id, (await make_user(db, label="catalog")).id


async def test_a_writer_of_the_removed_entry_cannot_touch_the_new_one(db, target):
    workspace_id, actor_id = target
    old_id = (await _save(db, workspace_id, actor_id)).id
    await remove(db, workspace_id, KEY, expected_revision=1, expected_id=old_id)
    added = await _save(db, workspace_id, actor_id, enabled=False)
    new_id = added.id
    assert (new_id != old_id, added.revision) == (True, 1)
    with pytest.raises(RevisionConflict):
        await _save(db, workspace_id, actor_id, revision=1, entry_id=old_id)
    with pytest.raises(RevisionConflict):
        await remove(db, workspace_id, KEY, expected_revision=1, expected_id=old_id)
    assert await _state(db, workspace_id) == [(new_id, False, 1)]


@pytest.mark.parametrize("entry_id", [None, "", UNKNOWN_ID, 1])
async def test_a_change_without_the_right_id_is_a_conflict(db, target, entry_id):
    workspace_id, actor_id = target
    stored_id = (await _save(db, workspace_id, actor_id)).id
    with pytest.raises(RevisionConflict):
        await _save(db, workspace_id, actor_id, enabled=False, revision=1, entry_id=entry_id)
    with pytest.raises(RevisionConflict):
        await remove(db, workspace_id, KEY, expected_revision=1, expected_id=entry_id)
    assert await _state(db, workspace_id) == [(stored_id, True, 1)]


async def test_the_id_may_be_left_out_only_for_a_new_entry(db, target):
    workspace_id, actor_id = target
    values = {"enabled": True, "manifest_digest": "a" * 64, "version": "1.0.0", "settings": {}, "permissions": [],
              "actor_id": actor_id, "capabilities": ["review.check"]}
    await save(db, workspace_id, KEY, expected_revision=0, **values)
    with pytest.raises(RevisionConflict):
        await save(db, workspace_id, KEY, expected_revision=1, **values)
    with pytest.raises(RevisionConflict):
        await remove(db, workspace_id, KEY, expected_revision=1)


@pytest.mark.parametrize("entry_id", ["", UNKNOWN_ID, 1])
async def test_a_new_entry_names_no_id(db, target, entry_id):
    workspace_id, actor_id = target
    with pytest.raises(RevisionConflict):
        await _save(db, workspace_id, actor_id, entry_id=entry_id)
    assert await _state(db, workspace_id) == []


async def test_the_right_id_with_a_stale_revision_is_a_conflict(db, target):
    workspace_id, actor_id = target
    entry_id = (await _save(db, workspace_id, actor_id)).id
    await _save(db, workspace_id, actor_id, revision=1, entry_id=entry_id)
    with pytest.raises(RevisionConflict):
        await _save(db, workspace_id, actor_id, enabled=False, revision=1, entry_id=entry_id)
    with pytest.raises(RevisionConflict):
        await remove(db, workspace_id, KEY, expected_revision=1, expected_id=entry_id)
    assert await _state(db, workspace_id) == [(entry_id, True, 2)]


async def test_an_id_of_another_workspace_is_a_conflict(db, target):
    workspace_id, actor_id = target
    other_id = (await make_project(db)).id
    own, foreign = (await _save(db, workspace_id, actor_id)).id, (await _save(db, other_id, actor_id)).id
    with pytest.raises(RevisionConflict):
        await _save(db, workspace_id, actor_id, enabled=False, revision=1, entry_id=foreign)
    with pytest.raises(RevisionConflict):
        await remove(db, workspace_id, KEY, expected_revision=1, expected_id=foreign)
    assert await _state(db, workspace_id) + await _state(db, other_id) == [(own, True, 1), (foreign, True, 1)]
