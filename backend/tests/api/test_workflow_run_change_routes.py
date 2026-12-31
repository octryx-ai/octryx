"""The change routes of a workflow run answer its readers only, for repositories they may read."""

from __future__ import annotations

import uuid

import pytest

from app.models import UserProject
from tests.change_view_support import device_change, repository, workflow_run
from tests.knowledge_evidence_seed_support import seed_member, seed_outsider, seed_workspace
from tests.policy_engine_support import bearer
from tests.services.auth.api_key_support import key_headers

pytestmark = pytest.mark.asyncio

PATH, BASE = "acme/service", "a" * 40
PATCH = "diff --git a/app.py b/app.py\n--- a/app.py\n+++ b/app.py\n@@ -1,2 +1,2 @@\n one\n-two\n+TWO\n"


def _url(run_id: str, suffix: str = "") -> str:
    return f"/api/v1/workflow-runs/{run_id}/change{suffix}"


async def _world(db):
    workspace = await seed_workspace(db)
    member = await seed_member(db, workspace_id=workspace, role="member")
    record = await repository(db, workspace, PATH)
    run = await workflow_run(db, member, workspace, PATH, base_sha=BASE, device_change=device_change(BASE, PATCH))
    await db.commit()
    return workspace, member, record, run


async def test_a_reader_lists_the_repositories_and_reads_the_change(client, db):
    _, member, record, run = await _world(db)
    listed = await client.get(_url(run.id, "/repositories"), headers=bearer(member))
    assert listed.status_code == 200, listed.text
    assert listed.json() == {"run_id": run.id, "complete": True, "repositories": [
        {"repository_id": record.id, "repository": f"github:{PATH}", "has_change_record": True}]}

    params = {"repository_ids": record.id}
    view = await client.get(_url(run.id), params=params, headers=bearer(member))
    assert view.status_code == 200, view.text
    assert listed.headers["cache-control"] == view.headers["cache-control"] == "private, no-store"
    [entry] = view.json()["checkouts"]
    assert (entry["state"], entry["source"], entry["base"]) == ("available", "device_patch", BASE)
    assert [line["text"] for line in entry["files"][0]["hunks"][0]["lines"]] == ["one", "two", "TWO"]

    same = await client.get(_url(run.id), headers=bearer(member),
                            params={**params, "expected_revision": view.json()["revision"]})
    assert same.json() == view.json()
    stale = await client.get(_url(run.id), headers=bearer(member), params={**params, "expected_revision": "sha256:0"})
    assert (stale.status_code, stale.json()["detail"]["code"]) == (409, "change_view_stale")


async def test_a_repository_that_is_not_readable_on_the_run_refuses_the_view(client, db):
    workspace, member, record, run = await _world(db)
    unrelated = await repository(db, workspace, "acme/unrelated")
    foreign = await repository(db, await seed_workspace(db), PATH)
    await db.commit()

    async def refusal(*ids: str) -> tuple[int, dict]:
        response = await client.get(_url(run.id), params={"repository_ids": list(ids)}, headers=bearer(member))
        return response.status_code, response.json()["detail"]

    unknown = await refusal(record.id, str(uuid.uuid4()))
    assert (unknown[0], unknown[1]["code"]) == (404, "unknown_repository")
    assert await refusal(record.id, unrelated.id) == await refusal(record.id, foreign.id) == unknown

    record.config_json = {"operation_policy": {"read": False}}
    await db.commit()
    assert await refusal(record.id) == unknown
    record.config_json, record.is_active = {"operation_policy": {"read": True}}, False
    await db.commit()
    assert await refusal(record.id) == unknown


@pytest.mark.parametrize("suffix", ["", "/repositories"])
async def test_someone_without_the_run_cannot_tell_it_from_an_unknown_one(client, db, suffix):
    _, _, record, run = await _world(db)
    elsewhere = await seed_member(db, workspace_id=await seed_workspace(db), role="owner")
    outsider = await seed_outsider(db)
    await db.commit()
    params = {"repository_ids": record.id}
    assert (await client.get(_url(run.id, suffix), params=params)).status_code == 401
    for caller in (outsider, elsewhere):
        known = await client.get(_url(run.id, suffix), params=params, headers=bearer(caller))
        unknown = await client.get(_url(str(uuid.uuid4()), suffix), params=params, headers=bearer(caller))
        assert (known.status_code, known.json()["detail"]) == (404, unknown.json()["detail"])
        assert known.json()["detail"]["code"] == "unknown_run"


@pytest.mark.parametrize("suffix", ["", "/repositories"])
async def test_a_key_needs_both_scopes_and_stays_in_its_workspace(client, db, suffix):
    workspace, member, record, run = await _world(db)
    other = await seed_workspace(db)
    db.add(UserProject(user_id=member, project_id=other, role="member"))
    await db.commit()

    async def answer(scopes: list[str], bound: str):
        headers = await key_headers(db, member, scopes, project_id=bound)
        return await client.get(_url(run.id, suffix), params={"repository_ids": record.id}, headers=headers)

    for scopes, missing in ((["workflow:read"], "source_control:read"), (["source_control:read"], "workflow:read")):
        refused = await answer(scopes, workspace)
        assert (refused.status_code, refused.json()["detail"]["required_scope"]) == (403, missing)
    both = ["workflow:read", "source_control:read"]
    assert (await answer(both, other)).status_code == 404
    assert (await answer(both, workspace)).status_code == 200


async def test_a_view_names_its_repositories(client, db):
    _, member, _, run = await _world(db)
    assert (await client.get(_url(run.id), headers=bearer(member))).status_code == 422
    blank = await client.get(_url(run.id), params={"repository_ids": " "}, headers=bearer(member))
    assert (blank.status_code, blank.json()["detail"]["code"]) == (422, "repository_ids_invalid")
