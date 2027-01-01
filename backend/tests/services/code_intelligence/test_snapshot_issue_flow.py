"""Issue references in the stored history of published GitHub snapshots, followed through to their evidence."""

from types import SimpleNamespace

import httpx
import pytest
from octryx_code_intelligence.history import issue_references

from app.models import BuiltInToolConfig, KnowledgeSourceConnector, WorkItem
from app.services.code_intelligence import github_issue_reader, storage_runtime
from app.services.code_intelligence.work_evidence import attach_work_evidence
from app.services.code_intelligence.workspace_change_impact import get_workspace_change_impact
from app.services.snapshot_graph import _publish
from tests.knowledge_evidence_seed_support import seed_member
from tests.services.code_intelligence.workspace_graph_support import add_graph, add_repository, add_workspace

pytestmark = pytest.mark.asyncio

API, WEB = "a" * 40, "b" * 40
API_FILE, WEB_FILE = "src/cache.py", "src/view.py"
WEB_ISSUE = "https://github.com/acme/web/issues/9"
OTHER_ISSUE = "https://github.com/acme/other/issues/5"
API_MESSAGE = f"Fix #7\n\nSee {WEB_ISSUE} and {OTHER_ISSUE}"


@pytest.fixture(autouse=True)
def storage(tmp_path, monkeypatch):
    monkeypatch.setattr(storage_runtime, "_CODE_INTELLIGENCE_DIR", tmp_path)


@pytest.fixture
def requested(monkeypatch):
    paths = []

    def answer(request):
        paths.append(request.url.path)
        _, _, owner, name, _, number = request.url.path.split("/")
        path = f"{owner}/{name}/issues/{number}"
        return httpx.Response(200, json={
            "number": int(number), "title": f"Remote {name} {number}",
            "body": f"Cause: The {name} cache kept expired entries.",
            "html_url": f"https://github.com/{path}", "url": f"https://api.github.com/repos/{path}"})

    monkeypatch.setattr(github_issue_reader, "egress_transport", lambda _connection: httpx.MockTransport(answer))
    return paths


async def _snapshot(db, workspace, slug, record_name, revision, path, message, *, state="active"):
    source = KnowledgeSourceConnector(
        project_id=workspace, connector_key=f"github-{slug}", kind="git_repository", state=state,
        scope={"remote": f"https://github.com/acme/{slug}.git", "head_commit": revision})
    db.add(source)
    await db.flush()
    repo = await add_repository(
        db, workspace, record_name, provider="knowledge_snapshot", graph_backend="native",
        config_json={"central_source": {"mode": "knowledge_snapshot", "connector_id": source.id}})
    history = {"commits": [{"commit": revision, "date": "2026-01-02", "basis": "file_history",
                            "references": issue_references(message)}], "warnings": []}
    # The same steps as ``refresh_snapshot_graph``: publish, then move the index out of the tree's directory.
    directory = storage_runtime.repository_storage_dir(repo.id)
    target = directory / workspace / repo.id
    target.mkdir(parents=True)
    repo.repo_root = str(_publish(target, revision, {path: b"value = 1\n"}, {path: history}))
    index = f"history-{revision}.json"
    (target / index).replace(directory / index)
    await add_graph(db, repo, {path: {"node_type": "file", "path": path}}, revision=revision)
    return repo.id


async def _seed(db, *, api_state="active"):
    workspace = await add_workspace(db)
    member = SimpleNamespace(id=await seed_member(db, workspace_id=workspace, role="viewer"))
    # The connection may read a third repository too, so only the selection keeps that one out.
    db.add(BuiltInToolConfig(tool_name="github", project_id=workspace, is_active=True, config={
        "github_token": "fake-token", "github_allowed_repositories": ["acme/api", "acme/web", "acme/other"]}))
    # Each record is named after the other repository: a name must never decide the origin.
    api = await _snapshot(db, workspace, "api", "acme/web", API, API_FILE, API_MESSAGE, state=api_state)
    web = await _snapshot(db, workspace, "web", "acme/api", WEB, WEB_FILE, "Fix #7")
    # The same number as the bare reference in ``api``, but an issue of ``web``.
    item = WorkItem(
        project_id=workspace, source_type="github", source_instance=f"github-{workspace}", source_key="#7",
        source_url="https://github.com/acme/web/issues/7", title="Stored web 7",
        description="Cause: The page held an old lock.")
    db.add(item)
    await db.flush()
    return SimpleNamespace(workspace=workspace, member=member, api=api, web=web, item_id=item.id)


async def _history(db, seeded, files):
    selected = [repository for repository, _, _ in files]
    result = await get_workspace_change_impact(
        db, workspace_id=seeded.workspace, repository_ids=selected, files=files)
    assert "insights_unavailable" not in result
    assert len(result["analyzed_files"]) == len(files)
    await attach_work_evidence(db, seeded.member, seeded.workspace, result["insights"], repository_ids=selected)
    rows = [row for row in result["insights"] if row["kind"] == "history"]
    found = {(row["repository"], row.get("ticket")): row for row in rows}
    assert len(found) == len(rows)
    return found


def _evidence(row):
    quotes = [excerpt["quote"] for excerpt in row.get("rationale", [])]
    return row.get("source_url"), row.get("work_item_id"), row.get("work_item_title"), quotes


NOTHING = (None, None, None, [])
API_7 = ("https://github.com/acme/api/issues/7", None, "Remote api 7", ["The api cache kept expired entries."])
WEB_9 = (WEB_ISSUE, None, "Remote web 9", ["The web cache kept expired entries."])


async def test_stored_references_reach_only_the_issue_they_name(db, requested):
    seeded = await _seed(db)
    found = await _history(db, seeded, [(seeded.api, API, API_FILE), (seeded.web, WEB, WEB_FILE)])
    assert {key: _evidence(row) for key, row in found.items()} == {
        (seeded.api, "#7"): API_7,
        (seeded.api, WEB_ISSUE): WEB_9,
        (seeded.api, OTHER_ISSUE): NOTHING,
        (seeded.web, "#7"): (None, seeded.item_id, "Stored web 7", ["The page held an old lock."]),
    }
    assert sorted(requested) == ["/repos/acme/api/issues/7", "/repos/acme/web/issues/9"]


async def test_a_url_to_a_repository_that_is_not_selected_is_not_followed(db, requested):
    seeded = await _seed(db)
    found = await _history(db, seeded, [(seeded.api, API, API_FILE)])
    assert {key: _evidence(row) for key, row in found.items()} == {
        (seeded.api, "#7"): API_7,
        (seeded.api, WEB_ISSUE): NOTHING,
        (seeded.api, OTHER_ISSUE): NOTHING,
    }
    assert requested == ["/repos/acme/api/issues/7"]


async def test_a_snapshot_without_an_active_source_keeps_its_history_but_gets_no_evidence(db, requested):
    seeded = await _seed(db, api_state="paused")
    found = await _history(db, seeded, [(seeded.api, API, API_FILE), (seeded.web, WEB, WEB_FILE)])
    # The bare number must not fall back to the only stored item with that number.
    assert _evidence(found[seeded.api, "#7"]) == NOTHING
    assert _evidence(found[seeded.api, WEB_ISSUE]) == NOTHING
    assert found[seeded.web, "#7"]["work_item_id"] == seeded.item_id
    assert requested == []
