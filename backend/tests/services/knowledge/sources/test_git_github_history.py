"""A github.com snapshot records which issues its commits name, read at the pinned commit and without private text."""

# ruff: noqa: F811  (the shared ``dns`` fixture is imported, then requested by name)
from __future__ import annotations

import json
from unittest.mock import AsyncMock

import httpx
import pytest

from app.models import CodeRepository
from app.models.project.knowledge_source_sync import KnowledgeSourceConnector
from app.services.code_intelligence import storage_runtime, work_evidence
from app.services.code_intelligence.change_evidence import change_evidence
from app.services.code_intelligence.workspace_scope import load_workspace_scope
from app.services.knowledge.access.authorization import authorize_workspace
from app.services.knowledge.sources.sync import git_github_history as module
from app.services.knowledge.sources.sync.config import validate_config
from app.services.knowledge.sources.sync.git_http import GitHostReader
from app.services.knowledge.sources.sync.service import configure_connector
from app.services.knowledge.sources.sync.service_run import run_connector
from tests.knowledge_evidence_runtime_support import build_runtime
from tests.knowledge_evidence_seed_support import fetch_user, seed_member, seed_workspace
from tests.services.knowledge.sources.knowledge_github_support import dns  # noqa: F401 - fixture
from tests.services.knowledge.sources.test_knowledge_github_empty_repository import OWNER, REPO, SHA, TOKEN, FakeGitHub

pytestmark = pytest.mark.asyncio

PATH = "src/sample.py"
OLD = "b" * 40


def _commit(sha, message, date="2025-03-01T23:30:00Z"):
    person = {"name": "Private Person", "email": "private@example.invalid", "date": date}
    return {"sha": sha, "commit": {"message": message, "author": person, "committer": person},
            "author": {"login": "private-login"}}


COMMITS = [_commit(SHA, "Fix private render (#12)\n\nprivate body"), _commit(OLD, "Private start, see #7")]


class HistoryGitHub(FakeGitHub):
    def __init__(self, **values):
        super().__init__(**values)
        self.listings = []

    def handler(self, request):
        if request.url.path != f"/repos/{OWNER}/{REPO}/commits":
            return super().handler(request)
        assert request.url.host == "api.github.com"
        self.listings.append(dict(request.url.params))
        return httpx.Response(200, json=COMMITS)


async def test_a_published_github_snapshot_leads_to_the_issue_its_commit_names(db, dns, monkeypatch, tmp_path):
    monkeypatch.setattr(storage_runtime, "_CODE_INTELLIGENCE_DIR", tmp_path)
    workspace = await seed_workspace(db)
    user_id = await seed_member(db, workspace_id=workspace, role="admin")
    authorized = await authorize_workspace(db, current_user=await fetch_user(db, user_id), workspace_id=workspace)
    runtime, _, _ = build_runtime()
    config = validate_config(connector_key="bench", kind="git_repository", ref="main", fetch_mode="remote_git",
                             repository_url=f"https://github.com/{OWNER}/{REPO}")
    row = await configure_connector(db, authorized=authorized, actor_id=user_id, config=config)
    source_id = row.id
    repo = CodeRepository(
        project_id=workspace, name="bench", repo_root="/not-indexed", provider="knowledge_snapshot",
        graph_backend="code_graph", config_json={"central_source": {"connector_id": source_id},
                                                 "operation_policy": {"index": True, "read": True}})
    db.add(repo)
    await db.commit()
    github = HistoryGitHub(files={PATH: b"def render(): return 1\n"})

    run = await run_connector(
        db, runtime=runtime, authorized=authorized, row=await db.get(KnowledgeSourceConnector, source_id),
        actor_id=user_id, transport=httpx.MockTransport(github.handler))

    assert run.state == "completed"
    await db.refresh(repo)
    assert repo.last_index_status == "ready"
    assert github.listings == [{"sha": SHA, "path": PATH, "per_page": "6"}]
    stored = (tmp_path / repo.id / f"history-{SHA}.json").read_text()
    assert "private" not in stored.lower()
    assert json.loads(stored)["files"][PATH]["history"] == {"warnings": [], "commits": [
        {"commit": SHA, "date": "2025-03-01", "basis": "file_history", "references": ["#12"]},
        {"commit": OLD, "date": "2025-03-01", "basis": "file_history", "references": ["#7"]}]}

    scope = await load_workspace_scope(db, workspace_id=workspace, repository_ids=[repo.id])
    insights = await change_evidence(db, scope, {(repo.id, SHA, PATH)}, [])
    history = [item for item in insights if item["kind"] == "history"]
    assert [(item["code"], item["ticket"]) for item in history] == [
        ("change_at_revision", "#12"), ("earlier_change", "#7")]

    target = (OWNER, REPO, 12)
    asked = AsyncMock(return_value={target: {"title": "Render is slow", "description": ""}})
    monkeypatch.setattr("app.connector_packs.github.issue_evidence.read", asked)
    user = await fetch_user(db, user_id)
    await work_evidence.attach_work_evidence(db, user, workspace, insights, repository_ids=[repo.id])
    assert asked.await_args.args[3] == {target, (OWNER, REPO, 7)}
    assert history[0]["source_url"] == f"https://github.com/{OWNER}/{REPO}/issues/12"
    assert history[0]["work_item_title"] == "Render is slow" and "source_url" not in history[1]


async def _read(answer, paths, *, bearer=TOKEN):
    requests = []

    def handle(request):
        requests.append(request)
        return answer(request)

    reader = GitHostReader(transport=httpx.MockTransport(handle), bearer=bearer)
    return await module.read_github_histories(reader, f"{OWNER}/{REPO}", SHA, paths), requests


async def test_the_token_goes_to_the_api_and_the_path_is_sent_literally(dns):
    path = "src/a b&sha=main#1+.py"
    found, [request] = await _read(lambda _request: httpx.Response(200, json=COMMITS), [path])
    assert list(found) == [path]
    assert request.method == "GET" and request.url.host == "api.github.com"
    assert request.headers["authorization"] == f"Bearer {TOKEN}"
    assert dict(request.url.params) == {"sha": SHA, "path": path, "per_page": "6"}


async def test_older_commits_beyond_the_limit_are_reported():
    history = module.github_file_history([_commit(str(number) * 40, f"#{number}") for number in range(1, 7)])
    assert [row["references"] for row in history["commits"]] == [["#1"], ["#2"], ["#3"], ["#4"], ["#5"]]
    assert history["warnings"] == ["history_limit"]


@pytest.mark.parametrize("response", [
    httpx.Response(503),
    httpx.Response(200, content=b"not json"),
    httpx.Response(200, json={}),
    httpx.Response(200, json=[]),
    httpx.Response(200, json=[_commit("main", "#1")]),
    httpx.Response(200, json=[_commit(SHA, "#1", date=None)]),
])
async def test_one_unreadable_file_is_left_out_and_does_not_hide_the_others(dns, response):
    def answer(request):
        return response if request.url.params["path"] == "f0" else httpx.Response(200, json=COMMITS)

    found, requests = await _read(answer, [f"f{number}" for number in range(6)])
    assert sorted(found) == ["f1", "f2", "f3", "f4", "f5"] and len(requests) == 6


@pytest.mark.parametrize("status", [401, 403, 429])
async def test_a_refusal_or_rate_limit_stops_the_reads_and_keeps_what_was_found(dns, status):
    def answer(request):
        return httpx.Response(status if request.url.params["path"] == "f5" else 200, json=COMMITS)

    found, requests = await _read(answer, [f"f{number}" for number in range(12)])
    assert sorted(found) == ["f0", "f1", "f2", "f3", "f4", "f6", "f7"] and len(requests) == 8


async def test_a_moved_repository_is_not_followed(dns):
    def moved(_request):
        return httpx.Response(301, headers={"location": "https://api.github.com/repositories/1/commits"})

    found, requests = await _read(moved, [f"f{number}" for number in range(12)])
    assert found == {} and len(requests) == 4


async def test_the_number_of_files_is_bounded_and_lower_without_a_token(dns, monkeypatch):
    monkeypatch.setattr(module, "MAX_FILES", 6)
    monkeypatch.setattr(module, "MAX_ANONYMOUS_FILES", 2)
    paths = [f"f{number}" for number in range(9)]
    for bearer, count in ((TOKEN, 6), (None, 2)):
        found, requests = await _read(lambda _request: httpx.Response(200, json=COMMITS), paths, bearer=bearer)
        assert list(found) == paths[:count] and len(requests) == count
    assert "authorization" not in requests[0].headers


async def test_the_whole_read_has_a_time_limit(dns, monkeypatch):
    monkeypatch.setattr(module, "TIMEOUT_SECONDS", 0)
    found, _ = await _read(lambda _request: httpx.Response(200, json=COMMITS), ["f0"])
    assert found == {}
