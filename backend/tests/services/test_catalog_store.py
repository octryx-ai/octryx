"""The workspace integration store: one row per Workspace and integration, changed only at the revision it was read."""

from __future__ import annotations

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.models import AuditLog, User
from app.models.integration.catalog import WorkspaceIntegrationEntry
from app.services.data_access import Viewer, set_viewer
from app.services.integration_catalog.store import RevisionConflict, entries, remove, save
from app.services.project.private_workspace import ensure_private_workspace
from tests.agent_definition_revision_fixtures import make_project, make_user

KEY, OTHER_KEY = "octryx.conflict-markers", "octryx.trailing-whitespace"
DIGEST, NEW_DIGEST = "a" * 64, "b" * 64


async def _user(db) -> User:
    return await make_user(db, label="catalog")


def _values(actor: User, **changes) -> dict:
    return {"enabled": True, "manifest_digest": DIGEST, "version": "1.0.0", "settings": {"enabled_in_tests": True},
            "permissions": ["review.diff.read"], "capabilities": ["review.check"],
            "expected_revision": 0, "actor_id": actor.id, **changes}


async def _stored(db, workspace_id: str) -> list[tuple]:
    entry = WorkspaceIntegrationEntry
    return [tuple(row) for row in await db.execute(select(
        entry.integration_key, entry.enabled, entry.revision).where(entry.workspace_id == workspace_id))]


async def test_a_new_entry_keeps_every_value_at_revision_one(db):
    workspace, actor = await make_project(db), await _user(db)
    row = await save(db, workspace.id, KEY, **_values(actor))
    assert (row.workspace_id, row.integration_key, row.enabled, row.manifest_digest, row.version, row.revision) == (
        workspace.id, KEY, True, DIGEST, "1.0.0", 1)
    assert (row.settings_json, row.permissions_json) == ({"enabled_in_tests": True}, ["review.diff.read"])
    assert row.updated_by == actor.id and row.updated_at is not None and len(row.id) == 36
    assert await entries(db, workspace.id) == [row]


async def test_a_change_replaces_the_values_and_raises_the_revision(db):
    workspace, first, second = await make_project(db), await _user(db), await _user(db)
    created = await save(db, workspace.id, KEY, **_values(first))
    row_id, created_at = created.id, created.updated_at
    changed = await save(db, workspace.id, KEY, **_values(
        second, enabled=False, manifest_digest=NEW_DIGEST, version="1.1.0", settings={}, permissions=[],
        expected_revision=1, expected_id=row_id))
    assert (changed.id, changed.revision, changed.enabled, changed.manifest_digest, changed.version) == (
        row_id, 2, False, NEW_DIGEST, "1.1.0")
    assert (changed.settings_json, changed.permissions_json, changed.updated_by) == ({}, [], second.id)
    assert changed.updated_at >= created_at


@pytest.mark.parametrize("expected", [0, 1, 3])
async def test_a_stale_save_changes_nothing(db, expected):
    workspace, actor = await make_project(db), await _user(db)
    entry_id = (await save(db, workspace.id, KEY, **_values(actor))).id
    await save(db, workspace.id, KEY, **_values(actor, expected_revision=1, expected_id=entry_id))
    with pytest.raises(RevisionConflict):
        await save(db, workspace.id, KEY, **_values(actor, enabled=False, expected_revision=expected,
                                                    expected_id=entry_id if expected else None))
    assert await _stored(db, workspace.id) == [(KEY, True, 2)]


async def test_an_entry_that_is_gone_is_not_recreated_by_a_change(db):
    workspace, actor = await make_project(db), await _user(db)
    entry_id = (await save(db, workspace.id, KEY, **_values(actor))).id
    await remove(db, workspace.id, KEY, expected_revision=1, expected_id=entry_id)
    with pytest.raises(RevisionConflict):
        await save(db, workspace.id, KEY, **_values(actor, expected_revision=1, expected_id=entry_id))
    assert await _stored(db, workspace.id) == []


async def test_a_conflict_keeps_the_callers_open_work(db):
    workspace, actor = await make_project(db), await _user(db)
    await save(db, workspace.id, KEY, **_values(actor))
    db.add(AuditLog(user_id=actor.id, action="catalog.test", resource_type="test", resource_id=workspace.id))
    with pytest.raises(RevisionConflict):
        await save(db, workspace.id, KEY, **_values(actor))
    count = select(func.count()).select_from(AuditLog).where(AuditLog.action == "catalog.test")
    assert await db.scalar(count) == 1


async def test_the_caller_decides_whether_a_change_stays(db):
    workspace, actor = await make_project(db), await _user(db)
    await db.commit()
    workspace_id, values = workspace.id, _values(actor)
    await save(db, workspace_id, KEY, **values)
    await db.rollback()
    assert await _stored(db, workspace_id) == []


async def test_remove_needs_the_current_revision(db):
    workspace, actor = await make_project(db), await _user(db)
    entry_id = (await save(db, workspace.id, KEY, **_values(actor))).id
    await save(db, workspace.id, KEY, **_values(actor, expected_revision=1, expected_id=entry_id))
    for stale, stale_id in ((0, None), (1, entry_id), (3, entry_id)):
        with pytest.raises(RevisionConflict):
            await remove(db, workspace.id, KEY, expected_revision=stale, expected_id=stale_id)
    await remove(db, workspace.id, KEY, expected_revision=2, expected_id=entry_id)
    assert await entries(db, workspace.id) == []
    with pytest.raises(RevisionConflict):
        await remove(db, workspace.id, KEY, expected_revision=2, expected_id=entry_id)


async def test_a_removed_integration_can_be_added_again(db):
    workspace, actor = await make_project(db), await _user(db)
    entry_id = (await save(db, workspace.id, KEY, **_values(actor))).id
    await remove(db, workspace.id, KEY, expected_revision=1, expected_id=entry_id)
    assert (await save(db, workspace.id, KEY, **_values(actor, enabled=False))).enabled is False


async def test_workspaces_do_not_see_or_change_each_others_entries(db):
    one, two, actor = await make_project(db), await make_project(db), await _user(db)
    await save(db, one.id, OTHER_KEY, **_values(actor))
    await save(db, one.id, KEY, **_values(actor))
    entry_id = (await save(db, two.id, KEY, **_values(actor, enabled=False))).id
    assert [row.integration_key for row in await entries(db, one.id)] == [KEY, OTHER_KEY]
    await save(db, two.id, KEY, **_values(actor, enabled=False, expected_revision=1, expected_id=entry_id))
    await remove(db, two.id, KEY, expected_revision=2, expected_id=entry_id)
    assert sorted(await _stored(db, one.id)) == [(KEY, True, 1), (OTHER_KEY, True, 1)]


async def test_a_viewer_does_not_read_a_foreign_private_workspace(db):
    owner, stranger = await _user(db), await _user(db)
    workspace = await ensure_private_workspace(db, owner)
    await save(db, workspace.id, KEY, **_values(owner))
    workspace_id, viewers = workspace.id, (owner.id, stranger.id)
    await db.commit()
    db.expunge_all()
    seen = []
    for user_id in viewers:
        set_viewer(Viewer(user_id=user_id))
        seen.append(len(await entries(db, workspace_id)))
        await db.rollback()
    assert seen == [1, 0]


async def test_an_unknown_workspace_is_an_error_not_a_conflict(db):
    actor = await _user(db)
    with pytest.raises(IntegrityError):
        await save(db, "missing-workspace", KEY, **_values(actor))


async def test_stored_values_are_copies(db):
    workspace, actor = await make_project(db), await _user(db)
    settings, permissions = {"enabled_in_tests": True}, ["review.diff.read"]
    row = await save(db, workspace.id, KEY, **_values(actor, settings=settings, permissions=permissions))
    settings["enabled_in_tests"] = False
    permissions.append("review.write")
    assert (row.settings_json, row.permissions_json) == ({"enabled_in_tests": True}, ["review.diff.read"])


@pytest.mark.parametrize("changes", [
    {"enabled": 1}, {"manifest_digest": "a" * 63}, {"manifest_digest": "A" * 64}, {"manifest_digest": "a" * 64 + "\n"},
    {"manifest_digest": None}, {"version": ""}, {"version": "1" * 41}, {"version": 1}, {"settings": None},
    {"settings": {1: True}}, {"settings": {"limit": 1.5}}, {"settings": {"nested": {}}}, {"settings": {"unset": None}},
    {"permissions": "review.diff.read"}, {"permissions": [""]}, {"permissions": [1]},
    {"permissions": ["review.diff.read", "review.diff.read"]}, {"expected_revision": -1},
    {"expected_revision": True}, {"expected_revision": "0"}, {"actor_id": ""}, {"actor_id": None},
])
async def test_invalid_values_are_refused_before_any_write(db, changes):
    workspace, actor = await make_project(db), await _user(db)
    with pytest.raises(ValueError):
        await save(db, workspace.id, KEY, **_values(actor, **changes))
    assert await _stored(db, workspace.id) == []


@pytest.mark.parametrize("key", ["", "plain", "Octryx.checks", "octryx.checks\n", "a." + "b" * 80, None])
async def test_invalid_keys_are_refused(db, key):
    workspace, actor = await make_project(db), await _user(db)
    with pytest.raises(ValueError):
        await save(db, workspace.id, key, **_values(actor))
    with pytest.raises(ValueError):
        await remove(db, workspace.id, key, expected_revision=1)


async def test_errors_do_not_repeat_setting_values(db):
    workspace, actor = await make_project(db), await _user(db)
    with pytest.raises(ValueError) as refused:
        await save(db, workspace.id, KEY, **_values(actor, settings={"limit": ["entered-text"]}))
    assert "entered-text" not in str(refused.value)
