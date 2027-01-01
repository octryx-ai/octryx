"""The Workspace integration catalog API with the integrations this installation really ships."""

from __future__ import annotations

import json

import pytest
from sqlalchemy import select

from app.models import AuditLog
from tests.knowledge_evidence_seed_support import seed_member, seed_outsider, seed_workspace
from tests.policy_engine_support import bearer
from tests.services.auth.api_key_support import key_headers

pytestmark = pytest.mark.asyncio

KEY = "octryx.conflict-markers"


def _url(workspace_id: str, key: str = "") -> str:
    base = f"/api/v1/workspaces/{workspace_id}/integration-catalog"
    return f"{base}/{key}" if key else base


@pytest.fixture
async def workspace(db):
    workspace_id = await seed_workspace(db)
    owner = await seed_member(db, workspace_id=workspace_id, role="owner")
    await db.commit()
    return workspace_id, bearer(owner)


async def _enable(client, workspace_id, headers, *, revision=0, **changes):
    current = (await client.get(_url(workspace_id, KEY), headers=headers)).json()
    manifest = current["manifest"]
    body = {"enabled": True, "expected_revision": revision, "expected_id": current["entry_id"],
            "manifest_digest": manifest["digest"], "permissions": manifest["permissions"], **changes}
    return await client.put(_url(workspace_id, KEY), json=body, headers=headers)


async def _disable(client, workspace_id, headers, *, entry_id, revision):
    return await client.put(_url(workspace_id, KEY), headers=headers, json={
        "enabled": False, "expected_id": entry_id, "expected_revision": revision})


async def _remove(client, workspace_id, headers, *, entry_id, revision):
    return await client.delete(_url(workspace_id, KEY), headers=headers,
                               params={"expected_id": entry_id, "expected_revision": revision})


async def test_the_catalog_describes_what_can_be_enabled(client, workspace):
    workspace_id, headers = workspace
    listing = await client.get(_url(workspace_id), headers=headers)
    assert listing.status_code == 200, listing.text
    item = next(row for row in listing.json()["items"] if row["key"] == KEY)
    assert item["state"] == "not_configured" and item["revision"] == 0 and item["configuration"] is None
    assert item["entry_id"] is None
    manifest = item["manifest"]
    assert manifest["version"] == "1.0.0" and len(manifest["digest"]) == 64
    assert manifest["capabilities"] == ["review.check"] and manifest["permissions"] == ["review.diff.read"]
    [setting] = manifest["settings"]
    assert (setting["key"], setting["kind"], setting["default"]) == ("enabled_in_tests", "boolean", True)
    assert (await client.get(_url(workspace_id, KEY), headers=headers)).json() == item


async def test_enable_reconfigure_disable_and_remove(client, workspace):
    workspace_id, headers = workspace
    enabled = await _enable(client, workspace_id, headers)
    assert enabled.status_code == 200, enabled.text
    assert enabled.json()["state"] == "ready" and enabled.json()["revision"] == 1
    assert enabled.json()["configuration"]["settings"] == {"enabled_in_tests": True}
    assert enabled.json()["configuration"]["permissions"] == ["review.diff.read"]
    entry_id = enabled.json()["entry_id"]
    assert entry_id and (await client.get(_url(workspace_id, KEY), headers=headers)).json() == enabled.json()

    changed = await _enable(client, workspace_id, headers, revision=1, settings={"enabled_in_tests": False})
    assert changed.json()["revision"] == 2 and changed.json()["entry_id"] == entry_id
    assert changed.json()["configuration"]["settings"] == {"enabled_in_tests": False}

    disabled = await _disable(client, workspace_id, headers, entry_id=entry_id, revision=2)
    assert disabled.status_code == 200, disabled.text
    assert disabled.json()["state"] == "disabled"
    assert disabled.json()["configuration"]["permissions"] == []
    assert disabled.json()["configuration"]["settings"] == {"enabled_in_tests": False}

    # The stored settings survive a new consent that names none.
    again = await _enable(client, workspace_id, headers, revision=3)
    assert again.json()["configuration"]["settings"] == {"enabled_in_tests": False}

    removed = await _remove(client, workspace_id, headers, entry_id=entry_id, revision=4)
    assert removed.status_code == 200, removed.text
    assert (await client.get(_url(workspace_id, KEY), headers=headers)).json()["state"] == "not_configured"
    missing = await _remove(client, workspace_id, headers, entry_id=entry_id, revision=4)
    assert missing.status_code == 404 and missing.json()["detail"]["code"] == "integration_not_configured"


async def test_enabling_needs_consent_to_exactly_the_manifest(client, workspace):
    workspace_id, headers = workspace
    for changes, status, code in (
        ({"permissions": None}, 422, "consent_required"),
        ({"manifest_digest": None}, 422, "consent_required"),
        ({"permissions": []}, 422, "consent_required"),
        ({"permissions": ["review.diff.read", "repository.write"]}, 422, "consent_required"),
        ({"permissions": ["review.diff.read", "review.diff.read"]}, 422, "consent_required"),
        ({"manifest_digest": "0" * 64}, 409, "manifest_changed"),
    ):
        refused = await _enable(client, workspace_id, headers, **changes)
        assert (refused.status_code, refused.json()["detail"]["code"]) == (status, code), changes
    granting = await client.put(_url(workspace_id, KEY), headers=headers, json={
        "enabled": False, "expected_revision": 0, "permissions": ["review.diff.read"]})
    assert granting.status_code == 422 and granting.json()["detail"]["code"] == "permissions_not_allowed"
    assert (await client.get(_url(workspace_id, KEY), headers=headers)).json()["state"] == "not_configured"


async def test_settings_and_the_body_are_validated(client, workspace):
    workspace_id, headers = workspace
    for settings in ({"enabled_in_tests": "yes"}, {"enabled_in_tests": 1}, {"command": "rm"}):
        refused = await _enable(client, workspace_id, headers, settings=settings)
        assert refused.status_code == 422 and refused.json()["detail"]["code"] == "settings_invalid", settings
    for changes in ({"enabled": "true"}, {"revision": "0"}, {"revision": -1}, {"module": "os"}, {"settings": []},
                    {"manifest_digest": "short"}):
        assert (await _enable(client, workspace_id, headers, **changes)).status_code == 422, changes
    unknown = await client.put(_url(workspace_id, "acme.unknown"), json={"enabled": False, "expected_revision": 0},
                               headers=headers)
    assert unknown.status_code == 404 and unknown.json()["detail"]["code"] == "integration_unknown"
    assert (await client.get(_url(workspace_id, "acme.unknown"), headers=headers)).status_code == 404


async def test_a_stale_revision_changes_nothing(client, workspace):
    workspace_id, headers = workspace
    premature = await _enable(client, workspace_id, headers, revision=1)
    assert premature.status_code == 409 and premature.json()["detail"]["code"] == "revision_conflict"
    entry_id = (await _enable(client, workspace_id, headers)).json()["entry_id"]
    stale = await _enable(client, workspace_id, headers, settings={"enabled_in_tests": False})
    assert stale.status_code == 409 and stale.json()["detail"]["code"] == "revision_conflict"
    removal = await _remove(client, workspace_id, headers, entry_id=entry_id, revision=7)
    assert removal.status_code == 409 and removal.json()["detail"]["code"] == "revision_conflict"
    for incomplete in ({}, {"expected_id": entry_id}, {"expected_revision": 1}):
        assert (await client.delete(_url(workspace_id, KEY), params=incomplete, headers=headers)).status_code == 422
    current = (await client.get(_url(workspace_id, KEY), headers=headers)).json()
    assert current["revision"] == 1 and current["configuration"]["settings"] == {"enabled_in_tests": True}


async def test_an_entry_removed_and_added_again_refuses_what_was_read_before(client, workspace):
    workspace_id, headers = workspace
    old_id = (await _enable(client, workspace_id, headers)).json()["entry_id"]
    assert (await _remove(client, workspace_id, headers, entry_id=old_id, revision=1)).status_code == 200
    added = (await _disable(client, workspace_id, headers, entry_id=None, revision=0)).json()
    assert added["revision"] == 1 and added["entry_id"] not in (None, old_id)

    # Identity is judged before content: a stale writer learns of the conflict, not of bad settings.
    for changes in ({}, {"settings": {"command": "rm"}}, {"permissions": []}, {"manifest_digest": "0" * 64}):
        for expected_id in (old_id, None):
            stale = await _enable(client, workspace_id, headers, revision=1, expected_id=expected_id, **changes)
            assert (stale.status_code, stale.json()["detail"]["code"]) == (409, "revision_conflict"), changes
    assert (await _disable(client, workspace_id, headers, entry_id=old_id, revision=1)).status_code == 409
    removal = await _remove(client, workspace_id, headers, entry_id=old_id, revision=1)
    assert (removal.status_code, removal.json()["detail"]["code"]) == (409, "revision_conflict")
    assert (await client.get(_url(workspace_id, KEY), headers=headers)).json() == added


async def test_an_id_is_refused_where_nothing_is_configured(client, workspace):
    workspace_id, headers = workspace
    for revision in (0, 1):
        refused = await _enable(client, workspace_id, headers, revision=revision, expected_id="gone")
        assert (refused.status_code, refused.json()["detail"]["code"]) == (409, "revision_conflict")
    assert (await _enable(client, workspace_id, headers, expected_id="x" * 37)).status_code == 422


async def test_workspaces_do_not_see_or_change_each_other(client, db, workspace):
    workspace_id, headers = workspace
    other = await seed_workspace(db)
    other_owner = bearer(await seed_member(db, workspace_id=other, role="owner"))
    await db.commit()
    entry_id = (await _enable(client, workspace_id, headers)).json()["entry_id"]
    assert (await client.get(_url(other, KEY), headers=other_owner)).json()["state"] == "not_configured"

    foreign, unknown = _url(workspace_id, KEY), _url("no-such-workspace", KEY)
    read = {"expected_id": entry_id, "expected_revision": 1}
    for method, options in (("GET", {}), ("PUT", {"json": {"enabled": False, **read}}), ("DELETE", {"params": read})):
        hidden = await client.request(method, foreign, headers=other_owner, **options)
        absent = await client.request(method, unknown, headers=other_owner, **options)
        assert hidden.status_code == absent.status_code == 404, method
        assert {**hidden.json(), "request_id": ""} == {**absent.json(), "request_id": ""}, method
    assert (await client.get(_url(workspace_id), headers=other_owner)).status_code == 404
    outsider = bearer(await seed_outsider(db))
    await db.commit()
    assert (await client.get(_url(workspace_id), headers=outsider)).status_code == 404
    assert (await client.get(_url(workspace_id, KEY), headers=headers)).json()["state"] == "ready"


async def test_a_member_reads_but_never_grants(client, db, workspace):
    workspace_id, headers = workspace
    member = bearer(await seed_member(db, workspace_id=workspace_id, role="member"))
    await db.commit()
    assert (await client.get(_url(workspace_id), headers=member)).status_code == 200
    assert (await _enable(client, workspace_id, member)).status_code == 403
    entry_id = (await _enable(client, workspace_id, headers)).json()["entry_id"]
    disable = await _disable(client, workspace_id, member, entry_id=entry_id, revision=1)
    remove = await _remove(client, workspace_id, member, entry_id=entry_id, revision=1)
    assert disable.status_code == remove.status_code == 403
    client.cookies.clear()
    assert (await client.get(_url(workspace_id))).status_code == 401


async def test_an_api_key_never_reaches_the_catalog(client, db, workspace):
    workspace_id, _headers = workspace
    owner = await seed_member(db, workspace_id=workspace_id, role="owner")
    key = await key_headers(db, owner, ["admin", "read", "write"])
    client.cookies.clear()
    read = await client.get(_url(workspace_id), headers=key)
    write = await client.put(_url(workspace_id, KEY), json={"enabled": False, "expected_revision": 0}, headers=key)
    assert read.status_code == write.status_code == 403
    assert write.json()["detail"]["code"] == "scope_missing"


async def test_every_change_is_audited_without_setting_values(client, db, workspace):
    workspace_id, headers = workspace
    enabled = await _enable(client, workspace_id, headers, settings={"enabled_in_tests": False})
    entry_id = enabled.json()["entry_id"]
    await _enable(client, workspace_id, headers, settings={"enabled_in_tests": True})  # refused: stale
    await _disable(client, workspace_id, headers, entry_id=entry_id, revision=1)
    await _remove(client, workspace_id, headers, entry_id=entry_id, revision=2)
    rows = (await db.execute(select(AuditLog).where(
        AuditLog.project_id == workspace_id, AuditLog.resource_type == "integration_catalog_entry"))).scalars().all()
    by_action = {row.action: row for row in rows}
    assert len(rows) == 3 and set(by_action) == {
        "integration_catalog.enabled", "integration_catalog.disabled", "integration_catalog.removed"}
    assert all(row.resource_id == KEY and row.user_id for row in rows)
    enabled = by_action["integration_catalog.enabled"].details
    assert enabled["changed_settings"] == ["enabled_in_tests"]
    assert enabled["after"]["permissions"] == ["review.diff.read"] and len(enabled["after"]["manifest_digest"]) == 64
    assert by_action["integration_catalog.disabled"].details["changed_settings"] == []
    for row in rows:
        assert '"enabled_in_tests":' not in json.dumps(row.details)
