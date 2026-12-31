"""First-parent lineage comes from the pinned Data Center tree and never costs a file history."""

import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest
from octryx_code_intelligence.lineage import blob_id

from app.services.knowledge.sources.sync import git_datacenter_rest as rest
from app.services.knowledge.sources.sync import git_history, git_lineage
from app.services.knowledge.sources.sync.git_clone import GitCloneReader
from app.services.knowledge.sources.sync.git_config import GitScope, validate_git_scope

BASE = "https://git.example.org/bitbucket"
HEAD, SIDE, DIRECT, ROOT = "a" * 40, "b" * 40, "c" * 40, "d" * 40
PATH = "db/a.sql"
NEW, OLD = b"create index i on t (c); -- private", b"select 1; -- private"


def commit(sha, *parents, message=""):
    return {
        "id": sha,
        "message": message,
        "author": {"name": "Private Person"},
        "committerTimestamp": 1700000000000,
        "parents": [{"id": parent} for parent in parents],
    }


def change(path, kind="MODIFY", **values):
    return {"type": kind, "nodeType": "FILE", "path": {"toString": path}, **values}


class Server:
    # HEAD merges SIDE into DIRECT, whose parent is ROOT.

    def __init__(self):
        self.commits = [
            commit(HEAD, DIRECT, SIDE, message="Merge pull request #7 private"),
            commit(SIDE, DIRECT, message="DEMO-3 private"),
            commit(DIRECT, ROOT, message="DEMO-2 private"),
            commit(ROOT, message="DEMO-1 private"),
        ]
        self.changes = {
            HEAD: [change(PATH, contentId=blob_id(NEW)), change("private/unknown.sql", contentId=blob_id(NEW))],
            DIRECT: [change(PATH, contentId=blob_id(OLD))],
        }
        self.raw = {HEAD: NEW, DIRECT: OLD}
        self.failing = ()
        self.requests = []

    def __call__(self, request):
        path, params = request.url.path, request.url.params
        name = path.removeprefix("/bitbucket/rest/api/1.0/projects/TEAM/repos/demo")
        self.requests.append((name, dict(params)))
        if name in self.failing:
            return httpx.Response(503)
        if name == "/commits":
            assert params["until"] == HEAD
            if "path" in params:
                return self.page([commit(SIDE, DIRECT, message="DEMO-3 private")])
            assert params["merges"] == "include"
            start = int(params["start"])  # one commit per page: the server may lower the limit
            following = start + 1
            last = following == len(self.commits)
            return self.page(self.commits[start:following], isLastPage=last, nextPageStart=None if last else following)
        if name == "/changes":
            parents = {row["id"]: row["parents"][0]["id"] for row in self.commits if row["parents"]}
            assert params["since"] == parents[params["until"]]
            return self.page(self.changes[params["until"]], fromHash=params["since"], toHash=params["until"])
        assert name == "/raw/" + PATH
        return httpx.Response(200, content=self.raw[params["at"]])

    @staticmethod
    def page(values, **extra):
        return httpx.Response(200, json={"values": values, "isLastPage": True, **extra})


@pytest.fixture
def read(monkeypatch):
    monkeypatch.setenv("OCTRYX_BITBUCKET_DC_OIDC_REST", "true")
    monkeypatch.setattr(rest, "access_token", AsyncMock(return_value="test"))

    async def run(server):
        monkeypatch.setattr(git_history, "egress_transport", lambda kind: httpx.MockTransport(server))
        scope = GitScope.load(validate_git_scope(
            repository_url=BASE + "/projects/TEAM/repos/demo", datacenter_base=BASE,
            ref="main", include_globs=["**/*.sql"],
        ))
        reader = GitCloneReader(credential=SimpleNamespace(oidc=object()))
        return await git_history.read_histories(scope, reader, HEAD, [PATH])

    return run


@pytest.mark.asyncio
async def test_merge_and_direct_commits_are_verified_against_head(read):
    server = Server()
    result = await read(server)
    assert list(result) == [PATH]
    history = result[PATH]
    assert [row["commit"] for row in history["commits"]] == [SIDE]
    assert history["warnings"] == [] and history["lineage_complete"] is True
    shared = {"basis": "first_parent", "date": "2023-11-14"}
    assert history["lineage"] == [
        {"commit": HEAD, "references": ["#7", "DEMO-3"], "same_content": True, "checks": ["sql_index"], **shared},
        {"commit": DIRECT, "references": ["DEMO-2"], "same_content": False, "checks": [], **shared},
    ]
    assert "private" not in json.dumps(result).lower()
    compared = [params["until"] for name, params in server.requests if name == "/changes"]
    assert sorted(compared) == [HEAD, DIRECT]  # neither the merged side commit nor the root


@pytest.mark.asyncio
async def test_missing_blob_ids_are_replaced_by_a_byte_comparison(read):
    server = Server()
    server.changes = {HEAD: [change(PATH)], DIRECT: [change(PATH, contentId="abc")]}
    server.raw[DIRECT] = NEW
    rows = (await read(server))[PATH]["lineage"]
    assert [row["same_content"] for row in rows] == [True, True]


@pytest.mark.asyncio
async def test_unverified_content_is_never_the_same(read):
    server = Server()
    server.failing = ("/raw/" + PATH,)
    rows = (await read(server))[PATH]["lineage"]
    assert [(row["same_content"], row["checks"]) for row in rows] == [(False, []), (False, [])]


@pytest.mark.asyncio
async def test_a_move_away_is_a_change_without_content(read):
    server = Server()
    server.changes[DIRECT] = [change("db/b.sql", "MOVE", srcPath={"toString": PATH}, contentId=blob_id(NEW))]
    rows = (await read(server))[PATH]["lineage"]
    assert [(row["commit"], row["same_content"]) for row in rows] == [(HEAD, True), (DIRECT, False)]


@pytest.mark.asyncio
async def test_failed_changes_keep_the_file_history(read):
    server = Server()
    server.failing = ("/changes",)
    history = (await read(server))[PATH]
    assert len(history["commits"]) == 1
    assert (history["lineage"], history["lineage_complete"]) == ([], False)


@pytest.mark.asyncio
async def test_changes_of_another_commit_are_rejected(read, monkeypatch):
    server = Server()

    def page(values, **extra):
        if "toHash" in extra:
            extra["toHash"] = ROOT
        return Server.page(values, **extra)

    monkeypatch.setattr(server, "page", page)
    history = (await read(server))[PATH]
    assert (history["lineage"], history["lineage_complete"]) == ([], False)


@pytest.mark.asyncio
async def test_bounds_are_reported(read, monkeypatch):
    monkeypatch.setattr(git_lineage, "MAX_CHAIN", 1)
    monkeypatch.setattr(git_lineage, "MAX_RAW_READS", 0)
    history = (await read(Server()))[PATH]
    assert [(row["commit"], row["same_content"]) for row in history["lineage"]] == [(HEAD, False)]
    assert history["lineage_complete"] is False
