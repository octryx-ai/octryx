"""A config update changes a Workspace's model grant only by what it submits, and never by something unreadable."""

from __future__ import annotations

import pytest
from sqlalchemy import select

from app.models import AuditLog, Project
from app.services.model_access.policy import effective_model_policy, model_alias_access_decision

pytestmark = pytest.mark.asyncio

ONE, TWO, OTHER = "alias-one", "alias-two", "alias-other"
NARROW = {"allowed_aliases": [ONE], "allow_all_admitted_aliases": False, "denied_aliases": [TWO]}
ALL_BUT_TWO = {"allowed_aliases": [], "allow_all_admitted_aliases": True, "denied_aliases": [TWO]}


async def _workspace(client, auth_headers, policy: dict) -> str:
    created = await client.post("/api/v1/projects", headers=auth_headers, json={
        "name": "patched-policy", "config": {"owner": "platform", "model_policy": policy}})
    assert created.status_code == 200, created.text
    return created.json()["id"]


async def _stored(db, project_id: str) -> dict:
    # A column read: the stored JSON, not the instance the request left in the session.
    return (await db.execute(select(Project.config).where(Project.id == project_id))).scalar_one()


def _granted(config: dict) -> set[str]:
    effective = {"model_policy": effective_model_policy(config)}
    return {alias for alias in (ONE, TWO, OTHER) if model_alias_access_decision(alias, effective).allowed}


async def _patch(client, auth_headers, project_id: str, body: dict):
    return await client.patch(f"/api/v1/projects/{project_id}", headers=auth_headers, json=body)


@pytest.mark.parametrize("body", [
    {"description": "no config"}, {"config": None}, {"config": {}}, {"config": {"owner": "team"}},
    {"config": {"data_policy": {"classification": "internal"}}}, {"config": {"model_policy": {}}},
], ids=["no-config", "null-config", "empty-config", "other-key", "level", "empty-policy"])
@pytest.mark.parametrize("policy", [NARROW, {}], ids=["narrow", "nothing-granted"])
async def test_a_patch_without_a_policy_field_keeps_the_grant(client, auth_headers, db, policy, body):
    project_id = await _workspace(client, auth_headers, policy)
    before = (await _stored(db, project_id))["model_policy"]
    response = await _patch(client, auth_headers, project_id, body)
    assert response.status_code == 200, response.text
    assert (await _stored(db, project_id))["model_policy"] == response.json()["config"]["model_policy"] == before


@pytest.mark.parametrize(("policy", "patch", "stored"), [
    (NARROW, {"allowed_aliases": [f" {OTHER} ", OTHER]}, {**NARROW, "allowed_aliases": [OTHER]}),
    (NARROW, {"denied_aliases": [ONE]}, {**NARROW, "denied_aliases": [ONE]}),
    (NARROW, {"allowed_aliases": []}, {**NARROW, "allowed_aliases": []}),
    (NARROW, {"allow_all_admitted_aliases": True}, {**NARROW, "allow_all_admitted_aliases": True}),
    (ALL_BUT_TWO, {"allow_all_admitted_aliases": False}, {**ALL_BUT_TWO, "allow_all_admitted_aliases": False}),
], ids=["allowed", "denied", "emptied", "explicit-all", "all-off"])
async def test_a_partial_policy_changes_only_its_own_fields(client, auth_headers, db, policy, patch, stored):
    project_id = await _workspace(client, auth_headers, policy)
    response = await _patch(client, auth_headers, project_id, {"config": {"model_policy": patch}})
    assert response.status_code == 200, response.text
    config = await _stored(db, project_id)
    assert config["model_policy"] == response.json()["config"]["model_policy"] == stored
    assert config["owner"] == "platform"


UNREADABLE = [
    (None, "model_policy"),
    ([], "model_policy"),
    ("all", "model_policy"),
    ({"denied_alias": [TWO]}, "model_policy.denied_alias"),
    ({"denied_aliases": None}, "model_policy.denied_aliases"),
    ({"denied_aliases": TWO}, "model_policy.denied_aliases"),
    ({"allowed_aliases": [ONE, " "]}, "model_policy.allowed_aliases"),
    ({"allow_all_admitted_aliases": "false"}, "model_policy.allow_all_admitted_aliases"),
]


@pytest.mark.committed_db  # a session per request, as in production: only what a request committed is read back
@pytest.mark.parametrize(("patch", "field"), UNREADABLE)
async def test_an_unreadable_policy_is_refused_and_the_patch_changes_nothing(client, auth_headers, db, patch, field):
    project_id = await _workspace(client, auth_headers, ALL_BUT_TWO)
    before = await _stored(db, project_id)
    await db.rollback()  # ends this read, so the reads below see what the request committed
    response = await _patch(client, auth_headers, project_id, {
        "name": "renamed", "config": {"owner": "team", "model_policy": patch}})
    assert response.status_code == 422, response.text
    assert response.json()["detail"] == {"errors": [{"code": "model_policy_invalid", "field": field}]}
    assert await _stored(db, project_id) == before
    assert (await db.execute(select(Project.name).where(Project.id == project_id))).scalar_one() == "patched-policy"
    assert (await db.execute(select(AuditLog.id).where(
        AuditLog.resource_id == project_id, AuditLog.action == "admin.project_config.updated"))).first() is None


@pytest.mark.parametrize("route", ["/api/v1/projects/{}/config", "/admin/chat/api/panel/projects/{}/config"])
async def test_the_config_routes_hold_the_same_contract(client, auth_headers, db, route):
    project_id = await _workspace(client, auth_headers, ALL_BUT_TWO)
    url = route.format(project_id)
    refused = await client.put(url, headers=auth_headers, json={"model_policy": {"denied_aliases": TWO}})
    assert refused.status_code == 422, refused.text
    # PUT drops a top-level null before the merge: it stays a request that changes nothing.
    await client.put(url, headers=auth_headers, json={"model_policy": None, "tts": {"enabled": True}})
    assert _granted(await _stored(db, project_id)) == {ONE, OTHER}


async def _legacy_workspace(client, auth_headers, db, legacy) -> str:
    project_id = await _workspace(client, auth_headers, NARROW)
    project = await db.get(Project, project_id)
    project.config = {**project.config, "model_policy": legacy}
    await db.commit()
    return project_id


@pytest.mark.parametrize(("legacy", "patch", "stored"), [
    ({**NARROW, "note": "old"}, {"denied_aliases": []}, {**NARROW, "denied_aliases": []}),
    ({"allowed_aliases": [ONE, ""]}, {"denied_aliases": [TWO]}, NARROW),
    ({**ALL_BUT_TWO, "denied_aliases": ["", f" {TWO} ", None, 7, TWO]}, {"allowed_aliases": [ONE]},
     {**ALL_BUT_TWO, "allowed_aliases": [ONE], "denied_aliases": [TWO, "7"]}),
    ({**ALL_BUT_TWO, "denied_aliases": TWO}, {"allowed_aliases": [ONE]},
     {**ALL_BUT_TWO, "allowed_aliases": [ONE], "denied_aliases": []}),
    ({**NARROW, "allow_all_admitted_aliases": "true"}, {"denied_aliases": [TWO]}, NARROW),
    (None, {"allowed_aliases": [ONE]}, {**NARROW, "denied_aliases": []}),
], ids=["unknown-field", "blank-allowed", "untidy-denied", "denied-no-list", "allow-all-no-bool", "stored-null"])
async def test_a_kept_field_is_stored_as_the_admission_check_reads_it(client, auth_headers, db, legacy, patch, stored):
    project_id = await _legacy_workspace(client, auth_headers, db, legacy)
    response = await _patch(client, auth_headers, project_id, {"config": {"model_policy": patch}})
    assert response.status_code == 200, response.text
    assert (await _stored(db, project_id))["model_policy"] == stored


@pytest.mark.parametrize("legacy", [
    {"allowed_aliases": [ONE, "", None], "denied_aliases": [" "]},
    {"allow_all_admitted_aliases": True, "denied_aliases": ["", f" {TWO} "]},
    {"allow_all_admitted_aliases": 1, "allowed_aliases": [f" {ONE} "]},
])
async def test_tidying_kept_fields_changes_no_right(client, auth_headers, db, legacy):
    project_id = await _legacy_workspace(client, auth_headers, db, legacy)
    before = _granted(await _stored(db, project_id))
    response = await _patch(client, auth_headers, project_id, {"config": {"model_policy": {}}})
    assert response.status_code == 200, response.text
    assert _granted(await _stored(db, project_id)) == before


async def test_a_submitted_blank_is_refused_also_when_the_stored_list_holds_one(client, auth_headers, db):
    project_id = await _legacy_workspace(client, auth_headers, db, {"allowed_aliases": [ONE, ""]})
    response = await _patch(client, auth_headers, project_id, {"config": {"model_policy": {"allowed_aliases": [ONE, ""]}}})
    assert response.status_code == 422, response.text
    assert response.json()["detail"]["errors"][0]["field"] == "model_policy.allowed_aliases"
