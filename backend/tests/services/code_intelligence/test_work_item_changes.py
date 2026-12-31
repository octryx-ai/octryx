"""A Work Item leads to exactly the recorded commits and current files that name it, and to nothing similar."""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest
from octryx_code_intelligence.lineage import HistoricalChange, HistoricalCommit, LineageSelection

from app.models import KnowledgeSourceConnector
from app.services.code_intelligence import storage_runtime, work_item_changes
from app.services.code_intelligence.evidence_origins import repository_origins
from tests.knowledge_evidence_seed_support import seed_outsider
from tests.policy_engine_support import bearer
from tests.services.auth.api_key_support import key_headers
from tests.services.code_intelligence.work_item_changes_support import (
    HEAD,
    MERGE,
    OLD,
    OTHER_HEAD,
    _archive,
    _changes,
    _evidence,
    _index,
    _item,
    _merge,
    _row,
    _seed,
    _write,
)
from tests.services.code_intelligence.workspace_graph_support import add_repository, add_workspace

pytestmark = pytest.mark.asyncio


@pytest.fixture(autouse=True)
def storage(tmp_path, monkeypatch):
    monkeypatch.setattr(storage_runtime, "_CODE_INTELLIGENCE_DIR", tmp_path)
    return tmp_path


async def test_commits_and_files_are_found_across_repositories(db, storage):
    workspace, user = await _seed(db)
    item = await _item(db, workspace)
    api = await _archive(db, storage, workspace, "api", HEAD, {
        "a.py": [_merge(MERGE, "APP-21"), _row(OLD, "APP-21"), _row(MERGE, "APP-21", date="2026-01-03")],
        "b.py": [_merge(MERGE, "#4", "APP-21")], "c.py": [_row(HEAD, "APP-22")]})
    web = await _archive(db, storage, workspace, "web", OTHER_HEAD, {"view.py": [_row(OTHER_HEAD, "APP-21")]})
    plain = await add_repository(db, workspace, "plain")

    result = await _changes(db, workspace, user, api, web, plain)

    assert (result["status"], result["work_item_id"], result["limits_reached"]) == ("direct_evidence", item.id, [])
    found = [(row["repository"], row["revision"], row["commit"], row["files"]) for row in result["commits"]]
    assert found[0] == (api.id, HEAD, MERGE, ["a.py", "b.py"])
    assert sorted(found[1:]) == sorted([
        (api.id, HEAD, OLD, ["a.py"]), (web.id, OTHER_HEAD, OTHER_HEAD, ["view.py"])])
    assert result["commits"][0]["basis"] == ["file_history", "first_parent"]
    assert {row["commit"]: row["at_revision"] for row in result["commits"]} == {
        MERGE: False, OLD: False, OTHER_HEAD: True}
    assert all(row["references"] == ["APP-21"] for row in result["commits"])
    assert _evidence(result) == {
        api.id: "direct_evidence", web.id: "direct_evidence", plain.id: "not_indexed"}
    assert "Private title" not in json.dumps(result)

    # A repository that is not selected is neither read nor named.
    alone = await _changes(db, workspace, user, web)
    assert api.id not in json.dumps(alone) and len(alone["commits"]) == 1


async def test_similar_or_wrapped_keys_are_not_evidence(db, storage):
    workspace, user = await _seed(db)
    await _item(db, workspace)
    repo = await _archive(db, storage, workspace, "api", HEAD, {"APP-21.py": [
        _row(OLD, "APP-210", "XAPP-21", "app-21", "APP-2", "APP-21 password=example")]})
    result = await _changes(db, workspace, user, repo)
    assert (result["status"], result["commits"]) == ("no_direct_evidence", [])
    assert result["repositories"][0]["lineage_complete"] is True
    assert "password" not in json.dumps(result)


@pytest.mark.parametrize("change", ["revision", "basis", "commit", "date", "missing"])
async def test_an_unusable_index_is_not_reported_as_absence(db, storage, change):
    workspace, user = await _seed(db)
    await _item(db, workspace)
    good = await _archive(db, storage, workspace, "good", OTHER_HEAD, {"b.py": [_row(OLD, "APP-22")]})
    repo = await _archive(db, storage, workspace, "api", HEAD, {"a.py": [_row(OLD, "APP-21")]})
    index = _index(storage, repo, HEAD)
    data = json.loads(index.read_text())
    if change == "missing":
        index.unlink()
    else:
        target = data if change == "revision" else data["files"]["a.py"]["history"]["commits"][0]
        target[change] = "unexpected"
        _write(storage, repo, HEAD, data)
    result = await _changes(db, workspace, user, good, repo)
    assert (result["status"], result["commits"]) == ("evidence_unavailable", [])
    assert _evidence(result) == {good.id: "no_direct_evidence", repo.id: "history_unavailable"}


async def test_only_files_with_the_published_content_are_listed(db, storage):
    workspace, user = await _seed(db)
    await _item(db, workspace)
    repo = await _archive(db, storage, workspace, "api", HEAD, {
        "a.py": [_row(OLD, "APP-21")], "b.py": [_row(OLD, "APP-21")]})
    data = json.loads(_index(storage, repo, HEAD).read_text())
    data["files"]["a.py"]["digest"] = "0" * 64
    _write(storage, repo, HEAD, data)
    (commit,) = (await _changes(db, workspace, user, repo))["commits"]
    assert (commit["files"], commit["file_count"]) == (["b.py"], 1)

    data["files"]["b.py"]["digest"] = "0" * 64
    _write(storage, repo, HEAD, data)
    result = await _changes(db, workspace, user, repo)
    assert (result["status"], _evidence(result)) == ("evidence_unavailable", {repo.id: "files_not_current"})


async def test_a_snapshot_other_than_the_published_revision_is_not_read(db, storage):
    workspace, user = await _seed(db)
    await _item(db, workspace)
    repo = await _archive(db, storage, workspace, "api", HEAD, {"a.py": [_row(OLD, "APP-21")]})
    repo.repo_root = repo.repo_root.replace(HEAD, OTHER_HEAD)
    await db.flush()
    result = await _changes(db, workspace, user, repo)
    assert (result["status"], _evidence(result)) == ("evidence_unavailable", {repo.id: "history_unavailable"})


async def test_an_unreadable_item_looks_like_a_missing_one(db, storage):
    workspace, user = await _seed(db)
    repo = await _archive(db, storage, workspace, "api", HEAD, {"a.py": [_row(OLD, "APP-21")]})
    await _item(db, await add_workspace(db))
    foreign = await _changes(db, workspace, user, repo)
    await _item(db, workspace)
    outsider = await _changes(db, workspace, SimpleNamespace(id=await seed_outsider(db)), repo)
    assert foreign == outsider
    assert (foreign["status"], foreign["work_item_id"], foreign["commits"]) == ("work_item_not_found", None, [])
    assert _evidence(foreign) == {repo.id: "not_checked"}


async def test_two_items_with_the_same_key_are_ambiguous(db, storage):
    workspace, user = await _seed(db)
    repo = await _archive(db, storage, workspace, "api", HEAD, {"a.py": [_row(OLD, "APP-21")]})
    await _item(db, workspace)
    await _item(db, workspace, instance="two")
    result = await _changes(db, workspace, user, repo)
    assert (result["status"], result["work_item_id"], result["commits"]) == ("ambiguous_work_item", None, [])


async def test_a_number_counts_only_in_the_repository_it_belongs_to(db, storage):
    workspace, user = await _seed(db)
    await _item(db, workspace, "#7", kind="github", url="https://github.com/acme/web/issues/7")
    repos = {}
    for name, revision in (("api", HEAD), ("web", OTHER_HEAD)):
        source = KnowledgeSourceConnector(
            project_id=workspace, connector_key=f"github-{name}", kind="git_repository", state="active",
            scope={"remote": f"https://github.com/acme/{name}.git", "head_commit": revision})
        db.add(source)
        await db.flush()
        repos[name] = await _archive(
            db, storage, workspace, name, revision, {"a.py": [_row(OLD, "#7")]},
            config_json={"central_source": {"mode": "knowledge_snapshot", "connector_id": source.id}})
    unbound = await _archive(db, storage, workspace, "unbound", MERGE, {"a.py": [_row(OLD, "#7")]})

    result = await _changes(db, workspace, user, *repos.values(), unbound, key="#7")
    assert [row["repository"] for row in result["commits"]] == [repos["web"].id]
    assert _evidence(result) == {
        repos["api"].id: "no_direct_evidence", repos["web"].id: "direct_evidence", unbound.id: "origin_unknown"}
    assert (await _changes(db, workspace, user, repos["api"], key="#7"))["status"] == "no_direct_evidence"
    assert (await _changes(db, workspace, user, unbound, key="#7"))["status"] == "evidence_unavailable"


@pytest.mark.parametrize("reference", ["#7", "team/web#7"])
async def test_a_number_on_an_unrecognized_host_has_an_unknown_origin(db, storage, reference):
    workspace, user = await _seed(db)
    url = "https://git.example.test/team/web/-/issues/7"
    await _item(db, workspace, "#7", kind="custom_rest", url=url)
    source = KnowledgeSourceConnector(
        project_id=workspace, connector_key="self-hosted", kind="git_repository", state="active",
        scope={"remote": "https://git.example.test/team/web.git", "head_commit": HEAD})
    db.add(source)
    await db.flush()
    config = {"central_source": {"mode": "knowledge_snapshot", "connector_id": source.id}}
    repo = await _archive(
        db, storage, workspace, "web", HEAD, {"a.py": [_row(OLD, reference)]}, config_json=config)
    assert (await repository_origins(db, workspace, [repo]))[repo.id][0] == "https://git.example.test/team/web"

    result = await _changes(db, workspace, user, repo, key="#7")
    assert (result["status"], _evidence(result)) == ("evidence_unavailable", {repo.id: "origin_unknown"})

    # The address of the issue is complete by itself.
    data = json.loads(_index(storage, repo, HEAD).read_text())
    data["files"]["a.py"]["history"]["commits"] = [_row(OLD, url)]
    _write(storage, repo, HEAD, data)
    assert (await _changes(db, workspace, user, repo, key="#7"))["status"] == "direct_evidence"


@pytest.mark.parametrize("key", ["LONGPROJECT-5", "APP_ONE-5", "ISO-5"])
async def test_a_key_that_histories_cannot_hold_is_not_reported_as_absent(db, storage, key):
    workspace, user = await _seed(db)
    await _item(db, workspace, key)
    repo = await _archive(db, storage, workspace, "api", HEAD, {"a.py": [_row(OLD, "APP-22")]})
    result = await _changes(db, workspace, user, repo, key=key)
    assert (result["status"], _evidence(result)) == ("evidence_unavailable", {repo.id: "not_checked"})


async def test_an_unreadable_key_can_still_be_named_by_its_address(db, storage):
    workspace, user = await _seed(db)
    url = "https://tracker.example.test/browse/ISO-5"
    await _item(db, workspace, "ISO-5", url=url)
    repo = await _archive(db, storage, workspace, "api", HEAD, {"a.py": [_row(OLD, url)]})
    assert (await _changes(db, workspace, user, repo, key="ISO-5"))["status"] == "direct_evidence"


async def test_absence_covers_only_admitted_current_files(db, storage):
    # The lineage drops a commit that only deleted files, so its reference is in no recorded history.
    workspace, user = await _seed(db)
    await _item(db, workspace)
    deletion = HistoricalChange(HistoricalCommit(MERGE, (OLD,), "2026-01-03", ("APP-21",)), "gone.py", None, True)
    selection = LineageSelection({"a.py"})
    selection.add([deletion])
    assert (selection.changes, selection.limited) == ({}, False)
    repo = await _archive(db, storage, workspace, "api", HEAD, {"a.py": [_row(OLD, "APP-22")]})
    result = await _changes(db, workspace, user, repo)
    assert (result["status"], result["evidence_scope"]) == ("no_direct_evidence", "admitted_current_files")


@pytest.mark.parametrize("attested", [False, None])
async def test_absence_needs_an_attested_lineage(db, storage, attested):
    workspace, user = await _seed(db)
    await _item(db, workspace)
    repo = await _archive(db, storage, workspace, "api", HEAD, {
        "a.py": [_row(OLD, "APP-22")], "b.py": [_row(OLD, "APP-22")]})
    data = json.loads(_index(storage, repo, HEAD).read_text())
    history = data["files"]["b.py"]["history"]
    if attested is None:
        del history["lineage_complete"]
    else:
        history["lineage_complete"] = attested
    _write(storage, repo, HEAD, data)
    result = await _changes(db, workspace, user, repo)
    assert (result["status"], _evidence(result)) == ("evidence_unavailable", {repo.id: "history_unavailable"})
    assert result["repositories"][0]["lineage_complete"] is False

    # Recorded evidence stays valid, whether or not older history is missing.
    history["commits"] = [_row(OLD, "APP-21")]
    _write(storage, repo, HEAD, data)
    assert (await _changes(db, workspace, user, repo))["status"] == "direct_evidence"


async def test_limits_are_reported_and_keep_the_file_count(db, storage, monkeypatch):
    workspace, user = await _seed(db)
    await _item(db, workspace)
    repo = await _archive(db, storage, workspace, "api", HEAD, {
        "a.py": [_row(OLD, "APP-21"), _row(HEAD, "APP-21", date="2026-01-05")], "b.py": [_row(HEAD, "APP-21")]})
    monkeypatch.setattr(work_item_changes, "MAX_COMMITS", 1)
    monkeypatch.setattr(work_item_changes, "MAX_COMMIT_FILES", 1)
    result = await _changes(db, workspace, user, repo)
    (commit,) = result["commits"]
    assert (commit["commit"], commit["files"], commit["file_count"]) == (HEAD, ["a.py"], 2)
    assert result["limits_reached"] == ["commit_limit", "file_limit"]


async def test_the_route_serves_members_and_refuses_keys_and_closed_repositories(client, db, storage):
    workspace, user = await _seed(db)
    await _item(db, workspace)
    repo = await _archive(db, storage, workspace, "api", HEAD, {"a.py": [_row(OLD, "APP-21")]})
    closed = await add_repository(db, workspace, "closed", config_json={"operation_policy": {"read": False}})
    outsider = await seed_outsider(db)
    await db.commit()
    url = f"/api/v1/workspaces/{workspace}/repositories/code-graph/work-item-changes"
    params = {"repository_ids": [repo.id], "work_item_key": "APP-21"}

    response = await client.get(url, params=params, headers=bearer(user.id))
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "private, no-store"
    assert [row["files"] for row in response.json()["commits"]] == [["a.py"]]

    assert (await client.get(url, params=params)).status_code == 401
    assert (await client.get(url, params=params, headers=bearer(outsider))).status_code == 404
    both = {**params, "repository_ids": [repo.id, closed.id]}
    refused = await client.get(url, params=both, headers=bearer(user.id))
    assert (refused.status_code, refused.json()["detail"]["code"]) == (404, "repository_not_found")
    key = await key_headers(db, user.id, ["source_control:read"], project_id=workspace)
    denied = await client.get(url, params=params, headers=key)
    assert (denied.status_code, denied.json()["detail"]["code"]) == (403, "interactive_login_required")
    for value in ("", "a\x00b"):
        invalid = await client.get(url, params={**params, "work_item_key": value}, headers=bearer(user.id))
        assert invalid.status_code == 422
