"""The admin panel keeps an unpublished pack version in its owner's private Workspace until it is submitted, and archives
its own builds where the evidence check reads them."""

from __future__ import annotations

import pytest
from sqlalchemy import func, select

from app.config import get_settings
from app.models import EngineeringKnowledgePack, EngineeringKnowledgePackVersion, User
from app.services import workspace_root_service
from app.services.project.private_workspace import ensure_private_workspace
from app.tools.registry import execute_tool
from tests.knowledge_evidence_seed_support import seed_workspace
from tests.tools.misc.engineering_knowledge_pack_evidence_support import (
    VERSIONS,
    built_draft,
    cite_every_item,
    serve_sources,
    workspace_context,
)
from tests.tools.misc.engineering_knowledge_search_tools_support import _create_person

pytestmark = pytest.mark.asyncio
PANEL = "/admin/chat/api/panel/engineering-knowledge"


@pytest.fixture(autouse=True)
def _own_folders(monkeypatch, tmp_path) -> None:
    serve_sources(monkeypatch)
    monkeypatch.setattr(get_settings(), "artifact_store_dir", str(tmp_path / "data" / "artifacts"))
    monkeypatch.setattr(workspace_root_service, "APP_WORKSPACE_ROOT", tmp_path / "root")


@pytest.fixture
async def hidden(db, tmp_path) -> dict:
    # Another person's real build, blocked and therefore a draft, in that person's private Workspace.
    owner = await _create_person(db)
    private = (await ensure_private_workspace(db, await db.get(User, owner))).id
    draft = await built_draft(workspace_context(db, tmp_path, owner, private))
    await db.commit()
    return {**draft, "owner": owner}


async def _shared_version(db, tmp_path, hidden: dict) -> str:
    # The same owner drafts a version of the same pack in a Workspace that is not private.
    context = workspace_context(db, tmp_path, hidden["owner"], await seed_workspace(db))
    built = await execute_tool("build_engineering_knowledge_pack", dict(VERSIONS), context)
    assert built["pack_id"] == hidden["pack_id"], built
    await db.commit()
    return built["pack_version_id"]


async def _set_status(db, version_id: str, status: str) -> None:
    version = await db.get(EngineeringKnowledgePackVersion, version_id)
    version.status = status
    await db.commit()


async def _listed(client, collection: str) -> tuple[list[dict], int]:
    answer = await client.get(f"{PANEL}/{collection.replace('_', '-')}")
    assert answer.status_code == 200, answer.text
    return answer.json()[collection], answer.json()["total"]


async def _versions(db) -> int:
    return await db.scalar(select(func.count(EngineeringKnowledgePackVersion.id)))


async def test_a_pack_of_only_hidden_versions_answers_like_an_unknown_one(admin_client, db, hidden):
    before = await _versions(db)
    assert await _listed(admin_client, "packs") == ([], 0)
    for named in (hidden["pack_id"], hidden["pack_key"]):
        for method in ("GET", "DELETE"):
            answer = await admin_client.request(method, f"{PANEL}/packs/{named}")
            unknown = await admin_client.request(method, f"{PANEL}/packs/unknown")
            assert (answer.status_code, answer.json()["detail"]) == (404, unknown.json()["detail"])
    assert await _versions(db) == before


@pytest.mark.parametrize("method, action, body", [
    ("GET", "retrieval-index", None), ("POST", "publish", None), ("POST", "reject", {"reason": "no"}),
    ("POST", "assignments", {"scope_type": "global"}),
])
async def test_a_hidden_version_is_neither_searched_nor_decided_nor_assigned(
    admin_client, db, hidden, method, action, body
):
    async def ask(version_id: str):
        return await admin_client.request(method, f"{PANEL}/versions/{version_id}/{action}", json=body)

    answer, unknown = await ask(hidden["pack_version_id"]), await ask("unknown")
    assert (answer.status_code, answer.json()["detail"]) == (404, unknown.json()["detail"])
    version = await db.get(EngineeringKnowledgePackVersion, hidden["pack_version_id"], populate_existing=True)
    assert version.status == "draft"


async def test_build_runs_of_a_hidden_version_appear_with_its_submission(admin_client, db, hidden):
    assert await _listed(admin_client, "build_runs") == ([], 0)
    await _set_status(db, hidden["pack_version_id"], "pending_review")
    runs, total = await _listed(admin_client, "build_runs")
    assert total == 1 and runs[0]["pack_version_id"] == hidden["pack_version_id"]
    await _set_status(db, hidden["pack_version_id"], "draft")
    assert (await admin_client.get(f"{PANEL}/build-runs/{runs[0]['id']}")).status_code == 404


async def test_a_mixed_pack_shows_only_its_visible_versions_and_cannot_be_deleted(admin_client, db, tmp_path, hidden):
    shared = await _shared_version(db, tmp_path, hidden)
    (listed,), total = await _listed(admin_client, "packs")
    detail = await admin_client.get(f"{PANEL}/packs/{hidden['pack_id']}")
    assert total == 1 and listed["id"] == hidden["pack_id"]
    assert [version["id"] for version in detail.json()["versions"]] == [shared]
    assert hidden["pack_version_id"] not in detail.text and hidden["pack_version_id"] not in str(listed)

    refused = await admin_client.delete(f"{PANEL}/packs/{hidden['pack_id']}")

    assert refused.status_code == 409, refused.text
    assert not any(str(hidden[name]) in refused.text for name in ("pack_version_id", "pack_key", "owner"))
    assert await _versions(db) == 2

    await _set_status(db, hidden["pack_version_id"], "pending_review")
    detail = await admin_client.get(f"{PANEL}/packs/{hidden['pack_id']}")
    assert {version["id"] for version in detail.json()["versions"]} == {shared, hidden["pack_version_id"]}
    assert (await admin_client.delete(f"{PANEL}/packs/{hidden['pack_id']}")).status_code == 200
    assert await _versions(db) == 0
    assert await db.scalar(select(func.count(EngineeringKnowledgePack.id))) == 0


async def test_a_submitted_version_of_a_private_workspace_is_reviewed_as_before(admin_client, db, tmp_path, hidden):
    owner = hidden["owner"]
    private = (await ensure_private_workspace(db, await db.get(User, owner))).id
    context = workspace_context(db, tmp_path, owner, private)
    await cite_every_item(context, hidden)
    submitted = await execute_tool("pack_draft_finalize", {"pack_version_id": hidden["pack_version_id"]}, context)
    assert submitted["status"] == "pending_review", submitted
    await db.commit()

    published = await admin_client.post(f"{PANEL}/versions/{hidden['pack_version_id']}/publish")

    assert published.status_code == 200, published.text
    found = await admin_client.get(f"{PANEL}/versions/{hidden['pack_version_id']}/retrieval-index")
    assert found.json()["count"] > 0


async def test_a_blocked_panel_build_is_completed_with_its_own_facts(admin_client, db, tmp_path, auth_user):
    built = await admin_client.post(f"{PANEL}/build-runs", json={**VERSIONS, "allow_network": True})
    assert built.status_code == 200 and built.json()["status"] == "blocked", built.text
    assert not (tmp_path / "root").exists(), "the panel archives nothing under the app's own folder"
    context = workspace_context(db, tmp_path, auth_user.id)
    named = {"pack_version_id": built.json()["pack_version_id"]}
    draft = (await execute_tool("engineering_pack_get", {**named, "max_items": 50}, context))["pack"]
    assert draft["evidence_status"]["state"] == "current" and draft["evidence_facts"]

    await cite_every_item(context, draft)

    submitted = await execute_tool("pack_draft_finalize", named, context)
    assert submitted["status"] == "pending_review", submitted
