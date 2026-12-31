"""A linked account whose connector pack is gone: its owner can only remove it, and nothing names the platform."""

from __future__ import annotations

import pytest
from sqlalchemy import select

from app.models import AuditLog, UserLinkedAccount
from app.services.linked_accounts.contract import PLATFORMS
from tests.agent_definition_revision_fixtures import make_project, make_user
from tests.policy_engine_support import bearer

pytestmark = pytest.mark.asyncio

BASE = "/api/v1/users/{}/linked-accounts"


async def _linked(db, user_id: str) -> str:
    row = UserLinkedAccount(user_id=user_id, platform="github", username="alice-login", display_name="Alice Person",
                            verification_json={"detail": "GitHub knows this account"})
    db.add(row)
    await db.flush()
    return row.id


async def _stored(db) -> set[str]:
    return set((await db.execute(select(UserLinkedAccount.id))).scalars())


async def _removals(db) -> list[AuditLog]:
    return list((await db.execute(select(AuditLog).where(AuditLog.action == "linked_account.removed"))).scalars())


async def test_the_owner_sees_and_removes_a_dormant_account_that_names_no_platform(client, db, monkeypatch):
    owner = await make_user(db, label="dev")
    headers, owner_id = bearer(owner.id), owner.id
    row_id = await _linked(db, owner_id)
    await db.commit()
    before = (await client.get(BASE.format("me"), headers=headers)).json()
    assert before["dormant_accounts"] == [] and [item["platform"] for item in before["accounts"]] == ["github"]

    monkeypatch.delitem(PLATFORMS, "github")
    listed = await client.get(BASE.format("me"), headers=headers)
    assert listed.json()["dormant_accounts"] == [{"id": row_id, "identifier": "alice-login"}]
    assert listed.json()["accounts"] == [] and "github" not in listed.text.lower()

    removed = await client.delete(f"{BASE.format('me')}/{row_id}", headers=headers)
    assert (removed.status_code, removed.json()) == (200, {"state": "removed"})
    assert await _stored(db) == set()
    [entry] = await _removals(db)
    assert (entry.user_id, entry.resource_id) == (owner_id, row_id)
    assert (entry.details["platform"], entry.details["dormant"], entry.details["by_admin"]) == ("github", True, False)
    again = await client.delete(f"{BASE.format('me')}/{row_id}", headers=headers)
    assert again.status_code == 404 and len(await _removals(db)) == 1


async def test_a_dormant_account_cannot_be_saved_verified_or_addressed_by_its_platform(client, db, monkeypatch,
                                                                                       auth_headers, auth_user):
    row_id = await _linked(db, auth_user.id)
    project_id = (await make_project(db)).id
    await db.commit()
    monkeypatch.delitem(PLATFORMS, "github")
    for key in (row_id, "github"):
        path = f"{BASE.format('me')}/{key}"
        for answer in (
            await client.put(path, json={"identifier": "bob"}, headers=auth_headers),
            await client.post(f"{path}/verify", json={"project_id": project_id}, headers=auth_headers),
        ):
            assert (answer.status_code, answer.json()["reason"]) == (404, "unknown_platform")
            assert "github" not in answer.text.lower()
    by_name = await client.delete(f"{BASE.format('me')}/github", headers=auth_headers)
    assert by_name.status_code == 404 and "github" not in by_name.text.lower()
    assert await _stored(db) == {row_id} and await _removals(db) == []


async def test_other_users_neither_reach_nor_learn_of_a_dormant_account(client, db, monkeypatch, auth_headers):
    owner, other = await make_user(db, label="owner"), await make_user(db, label="other")
    owner_id, other_headers = owner.id, bearer(other.id)
    row_id = await _linked(db, owner_id)
    await db.commit()
    monkeypatch.delitem(PLATFORMS, "github")
    assert (await client.get(BASE.format("me"), headers=other_headers)).json()["dormant_accounts"] == []
    denied = await client.delete(f"{BASE.format(owner_id)}/{row_id}", headers=other_headers)
    assert (denied.status_code, denied.json()["reason"]) == (403, "not_your_account")
    foreign = await client.delete(f"{BASE.format('me')}/{row_id}", headers=other_headers)
    unknown = await client.delete(f"{BASE.format('me')}/no-such-id", headers=other_headers)
    assert (foreign.status_code, foreign.json()) == (unknown.status_code, unknown.json())
    assert foreign.status_code == 404 and await _stored(db) == {row_id}

    by_admin = (await client.get(BASE.format(owner_id), headers=auth_headers)).json()
    assert by_admin["dormant_accounts"] == [{"id": row_id, "identifier": ""}]
    removed = await client.delete(f"{BASE.format(owner_id)}/{row_id}", headers=auth_headers)
    assert removed.json() == {"state": "removed"}
    assert [entry.details["by_admin"] for entry in await _removals(db)] == [True]


async def test_the_id_of_an_account_in_use_is_no_removal_key(client, db, auth_headers, auth_user):
    row_id = await _linked(db, auth_user.id)
    await db.commit()
    refused = await client.delete(f"{BASE.format('me')}/{row_id}", headers=auth_headers)
    assert refused.status_code == 404 and await _stored(db) == {row_id}
