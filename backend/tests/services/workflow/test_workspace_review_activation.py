"""A workspace administrator changes the next Git review through the public HTTP API."""

from __future__ import annotations

import pytest

from app.services.integration_catalog.review import with_integrations
from tests.knowledge_evidence_seed_support import seed_member
from tests.policy_engine_support import bearer
from tests.scripted_pool_support import scripted_pool  # noqa: F401
from tests.services.workflow.test_review_sdk_checks import _due, _reviewed

pytestmark = pytest.mark.usefixtures("scripted_pool")


@pytest.mark.parametrize("disable", [False, True])
async def test_http_consent_controls_the_next_workflow_review(client, db, tmp_path, disable):
    run, _session, root = await _due(db, tmp_path)
    workspace = run.project_id
    headers = bearer(await seed_member(db, workspace_id=workspace, role="owner"))
    await db.commit()
    url = f"/api/v1/workspaces/{workspace}/integration-catalog/octryx.conflict-markers"
    item = await client.get(url, headers=headers)
    assert item.status_code == 200, item.text
    manifest = item.json()["manifest"]
    options = {"enabled": True, "expected_revision": item.json()["revision"],
               "manifest_digest": manifest["digest"], "permissions": manifest["permissions"]}
    result = await client.put(url, headers=headers, json=options)
    assert result.status_code == 200, result.text
    factory = with_integrations(None)
    if disable:
        result = await client.put(url, headers=headers, json={
            "enabled": False, "expected_revision": result.json()["revision"], "expected_id": result.json()["entry_id"]})
        assert result.status_code == 200, result.text
    (root / "merge.txt").write_text("<" * 7 + " ours\nfirst\n" + "=" * 7 + "\nsecond\n" + ">" * 7 + " theirs\n")
    await _reviewed(db, run, factory)
    review = run.context["review"]
    if disable:
        assert review["verdict"] == "pass" and "review_checks" not in review
    else:
        assert review["verdict"] == "changes"
        assert review["review_checks"]["checked"] == ["octryx.conflict-markers"]
        assert review["findings"][0]["file"] == "merge.txt"
